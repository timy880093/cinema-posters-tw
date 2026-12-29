// 接收網友回報，訪客內容只用來比對，連線網址全部固定
const host = 'timy880093.github.io';
const origin = 'https://' + host;
const snapshotUrl = origin + '/cinema-posters-tw/data.json';
const verifyUrl = 'https://challenges.cloudflare.com/turnstile/v0/siteverify';
const eventId = /^[a-z0-9-]{1,160}$/;

export function createHandler({url, key, turnstile, fetch = globalThis.fetch, now = Date.now}) {
  let events, expires = 0;

  function reply(status, body, cache = 'no-store') {
    return new Response(body === undefined ? null : JSON.stringify(body), {status, headers: {
      'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Methods': 'GET, POST',
      'Access-Control-Allow-Headers': 'content-type', 'Access-Control-Max-Age': '86400',
      'Cache-Control': cache, 'Content-Type': 'application/json', Vary: 'Origin',
    }});
  }

  async function read(address, options) {
    const response = await fetch(address, {...options, redirect: 'error', signal: AbortSignal.timeout(8000)});
    if (!response.ok) throw new Error(new URL(address).hostname + ' 回應 ' + response.status);
    return response.json();
  }

  const database = (name, values) => read(url + '/rest/v1/rpc/' + name, {
    method: 'POST', headers: {apikey: key, 'Content-Type': 'application/json'}, body: JSON.stringify(values),
  });

  const today = () => new Date(now() + 8 * 3600_000).toISOString().slice(0, 10);

  async function find(id) {
    if (now() > expires) {
      events = new Map((await read(snapshotUrl)).events.map(e => [e.id, e]));
      expires = now() + 5 * 60_000;
    }
    return events.get(id);
  }

  // 只收網站上仍適用且明列分店的活動
  async function accepts(report) {
    const e = await find(report.event);
    if (!e || !e.venues.includes(report.venue) || report.venue.startsWith('全台')) return false;
    const first = e.dates[0] || e.start, last = e.dates.at(-1) || e.end;
    return !(first && first > today()) && !(last && last < today());
  }

  // 代碼混入台灣日期與伺服器金鑰，隔天就對不起來
  async function visitor(ip) {
    const text = new TextEncoder();
    const secret = await crypto.subtle.importKey('raw', text.encode(turnstile), {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
    const code = await crypto.subtle.sign('HMAC', secret, text.encode(today() + '|' + ip));
    return [...new Uint8Array(code)].map(b => b.toString(16).padStart(2, '0')).join('');
  }

  async function submit(request) {
    const body = await request.text();
    if (body.length > 4096) return reply(413, {error: '內容過長'});
    let report;
    try { report = JSON.parse(body); } catch { return reply(400, {error: '格式錯誤'}); }
    const valid = report && typeof report === 'object' && typeof report.event === 'string' && eventId.test(report.event) &&
      typeof report.venue === 'string' && Number.isInteger(report.poster) && report.poster >= 0 && report.poster <= 15 &&
      typeof report.soldOut === 'boolean' && typeof report.token === 'string' && report.token && report.token.length <= 2048;
    // 訪客可自填 x-forwarded-for，只採平台入口設定的位址
    const ip = request.headers.get('cf-connecting-ip');
    if (!valid || !ip) return reply(400, {error: '格式錯誤'});
    if (!await accepts(report)) return reply(422, {error: '活動或分店目前不開放回報'});
    const check = await read(verifyUrl, {method: 'POST', body: new URLSearchParams({
      secret: turnstile, response: report.token, remoteip: ip,
    })});
    if (!check.success || check.hostname !== host || check.action !== 'report') return reply(403, {error: '真人驗證未通過'});
    const saved = await database('submit_report', {
      p_event: report.event, p_venue: report.venue, p_poster: report.poster,
      p_sold_out: report.soldOut, p_visitor: await visitor(ip),
    });
    return saved === true ? reply(201, {saved}) : reply(429, {error: '今天的回報次數已達上限'});
  }

  return async request => {
    if (request.headers.get('origin') !== origin) return reply(403, {error: '來源不符'});
    if (request.method === 'OPTIONS') return reply(204);
    try {
      if (request.method === 'POST') return await submit(request);
      if (request.method !== 'GET') return reply(405, {error: '不支援的方法'});
      const event = new URL(request.url).searchParams.get('event') || '';
      if (!eventId.test(event)) return reply(400, {error: '格式錯誤'});
      if (!await find(event)) return reply(200, {reports: []}, 'public, max-age=60');
      const rows = await database('report_summary', {p_event: event});
      const reports = rows.map(({sold_out: soldOut, ...row}) => ({...row, soldOut}));
      return reply(200, {reports}, 'public, max-age=60');
    } catch (error) {
      console.error(error.message);
      return reply(502, {error: '服務暫時無法使用'});
    }
  };
}
