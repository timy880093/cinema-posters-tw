import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHandler} from '../../supabase/functions/reports/handler.mjs';

const site = 'https://timy880093.github.io';
const event = {id: 'vieshow-a', venues: ['台北信義', '全台威秀影城'], start: '2026-12-22', end: '2026-12-25', dates: []};
const good = {event: 'vieshow-a', venue: '台北信義', poster: 0, soldOut: true, token: 'ok'};

function setup({at = '2026-12-22T04:00:00Z', saved = true, check = {}, broken, item = event} = {}) {
  const calls = [];
  const handler = createHandler({
    url: 'https://db.test', key: 'secret', turnstile: 'turnstile-secret', now: () => Date.parse(at),
    fetch: async (url, options) => {
      calls.push({url, options});
      if (broken && url.includes(broken)) return new Response('x', {status: 500});
      if (url.endsWith('data.json')) return Response.json({events: [item]});
      if (url.includes('siteverify')) {
        return Response.json({success: true, hostname: 'timy880093.github.io', action: 'report', ...check});
      }
      return Response.json(url.endsWith('submit_report') ? saved : [{venue: '台北信義', sold_out: true}]);
    },
  });
  const send = (body, {ip = '192.0.2.1', origin = site, method = 'POST', path = ''} = {}) => handler(new Request('https://fn.test/' + path, {
    method, headers: {...(origin && {origin}), 'x-forwarded-for': '198.51.100.9', ...(ip && {'cf-connecting-ip': ip})},
    ...(body !== undefined && {body: typeof body === 'string' ? body : JSON.stringify(body)}),
  }));
  const saves = () => calls.filter(c => c.url.endsWith('submit_report')).map(c => JSON.parse(c.options.body));
  return {send, saves, calls};
}

test('通過驗證的回報只存活動、分店、款式、狀態與每日代碼', async () => {
  const {send, saves} = setup();
  assert.equal((await send(good)).status, 201);
  await send(good, {ip: '192.0.2.2'});
  const [first, second] = saves();
  assert.deepEqual({...first, p_visitor: ''}, {
    p_event: 'vieshow-a', p_venue: '台北信義', p_poster: 0, p_sold_out: true, p_visitor: '',
  });
  assert.match(first.p_visitor, /^[0-9a-f]{64}$/);
  assert.notEqual(first.p_visitor, second.p_visitor);
  const next = setup({at: '2026-12-23T04:00:00Z'});
  await next.send(good);
  assert.notEqual(next.saves()[0].p_visitor, first.p_visitor);
  // 代碼在台灣午夜更換，早上 8 點前後仍算同一天
  const codes = [];
  for (const at of ['2026-12-22T23:59:00Z', '2026-12-23T00:01:00Z', '2026-12-23T16:00:00Z']) {
    const day = setup({at});
    await day.send(good);
    codes.push(day.saves()[0].p_visitor);
  }
  assert.equal(codes[0], codes[1]);
  assert.notEqual(codes[1], codes[2]);
});

test('無效內容在連線前拒絕', async () => {
  for (const body of ['{', 'null', '[]', {...good, event: '../x'}, {...good, venue: 1}, {...good, poster: 16},
    {...good, poster: 0.5}, {...good, soldOut: 'yes'}, {...good, token: ''}, {...good, token: 'x'.repeat(2049)}]) {
    const {send, calls} = setup();
    assert.equal((await send(body)).status, 400, JSON.stringify(body));
    assert.equal(calls.length, 0);
  }
  const {send, calls} = setup();
  assert.equal((await send('x'.repeat(5000))).status, 413);
  assert.equal((await send(good, {ip: ''})).status, 400);
  assert.equal((await send(good, {origin: 'https://evil.test'})).status, 403);
  assert.equal((await send(good, {origin: ''})).status, 403);
  assert.equal((await send(undefined, {method: 'DELETE'})).status, 405);
  assert.equal((await send(undefined, {method: 'OPTIONS'})).status, 204);
  assert.equal(calls.length, 0);
});

test('不存在、未開始、已結束或未指明分店的活動不收', async () => {
  for (const [body, options] of [
    [{...good, event: 'vieshow-b'}], [{...good, venue: '別家'}], [{...good, venue: '全台威秀影城'}],
    [good, {at: '2026-12-21T15:59:59Z'}], [good, {at: '2026-12-25T16:00:00Z'}],
    [good, {item: {...event, dates: ['2026-12-23', '2026-12-25']}}],
  ]) {
    const {send, saves, calls} = setup(options);
    assert.equal((await send(body)).status, 422);
    assert.equal(saves().length, 0);
    assert.ok(!calls.some(c => c.url.includes('siteverify')));
  }
  assert.equal((await setup({at: '2026-12-21T16:00:00Z'}).send(good)).status, 201);
});

test('真人驗證失敗、超過次數或外部服務故障時不誤報成功', async () => {
  for (const check of [{success: false}, {hostname: 'evil.test'}, {action: 'login'}]) {
    const {send, saves} = setup({check});
    assert.equal((await send(good)).status, 403);
    assert.equal(saves().length, 0);
  }
  assert.equal((await setup({saved: false}).send(good)).status, 429);
  for (const broken of ['data.json', 'siteverify', 'submit_report']) {
    const response = await setup({broken}).send(good);
    assert.equal(response.status, 502);
    assert.doesNotMatch(await response.text(), /secret/);
  }
});

test('統計只依活動編號讀取並短暫快取', async () => {
  const {send, calls} = setup();
  const response = await send(undefined, {method: 'GET', path: '?event=vieshow-a'});
  assert.deepEqual(await response.json(), {reports: [{venue: '台北信義', soldOut: true}]});
  assert.equal(response.headers.get('cache-control'), 'public, max-age=60');
  assert.equal(response.headers.get('access-control-allow-origin'), site);
  assert.deepEqual(JSON.parse(calls.at(-1).options.body), {p_event: 'vieshow-a'});
  assert.equal((await send(undefined, {method: 'GET', path: '?event=A%20B'})).status, 400);
  const count = calls.length;
  const unknown = await send(undefined, {method: 'GET', path: '?event=vieshow-z'});
  assert.deepEqual(await unknown.json(), {reports: []});
  assert.equal(calls.length, count, '不存在的活動不應查詢資料庫');
});
