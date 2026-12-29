import {after, before, test} from 'node:test';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright-core';

const site = new URL('../../site/', import.meta.url);
const base = 'https://example.test/cinema-posters-tw/';
const executablePath = process.env.CHROME_PATH || (process.platform === 'darwin'
  ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : '/usr/bin/google-chrome');
let browser;
before(async () => { browser = await chromium.launch({executablePath, headless: true}); });
after(async () => { await browser.close(); });

const now = '2026-12-22T15:59:30Z';
const spot = {
  id: 'spot', name: '光點華山電影館', url: 'https://www.spot-hs.org.tw/news/events.html',
  status: 'ok', lastSuccessAt: now,
};
const vieshow = {
  id: 'vieshow', name: '威秀影城', url: 'https://www.vscinemas.com.tw/event/index.aspx',
  status: 'partial', lastSuccessAt: null,
};
const listing = {
  id: 'vieshow-a', source: 'vieshow', movie: '星海', gift: '限量 A3 海報',
  week: 2, start: '2026-12-22', end: '2026-12-22', dates: [],
  venues: ['台北甲館'], sessions: 'IMAX 15:00 場', description: '購買兩張指定場次全票，可兌換一張海報',
  image: 'https://www.unicornpopcorn.com.tw/poster.jpg', imageKind: 'gift',
  url: 'https://www.vscinemas.com.tw/event/detail.aspx?id=11', checkedAt: now, origin: 'verified',
};
const events = [
  listing,
  {...listing, id: 'vieshow-b', venues: ['乙館'], sessions: '數位 2D 特別場',
    start: '2026-12-25', end: '2027-01-01', dates: ['2026-12-25', '2026-12-27', '2027-01-01'], week: 3},
  {...listing, id: 'spot-c', source: 'spot', movie: '八又二分之一', week: null, origin: 'automatic',
    start: '2026-12-19', end: '2026-12-23', venues: [], sessions: null, url: spot.url,
    image: 'https://www.spot-hs.org.tw/wide.jpg', imageKind: 'gift'},
  {...listing, id: 'vieshow-d', movie: '落日', start: '2026-12-01', end: '2026-12-21', image: null, imageKind: null},
  {...listing, id: 'vieshow-e', movie: '銀河', end: null, image: null, imageKind: null},
  {...listing, id: 'vieshow-f', movie: '曙光', start: null, end: null, imageKind: 'movie'},
];

function data(items = events) {
  return {
    version: 1, generatedAt: now, events: items,
    sources: [spot, vieshow].map(s => ({...s, count: items.filter(e => e.source === s.id).length})),
  };
}

async function visit(t, options = {}) {
  const page = await browser.newPage({
    locale: 'zh-TW', timezoneId: 'America/Los_Angeles', viewport: {width: options.width || 1280, height: 800},
  });
  page.setDefaultTimeout(5000);
  const errors = [], requests = [], refs = [];
  let reads = 0;
  page.on('pageerror', error => errors.push(error.message));
  t.after(async () => {
    await page.close();
    assert.deepEqual(errors, []);
  });
  await page.clock.install({time: new Date(now)});
  await page.route('**/*', async route => {
    const request = route.request();
    const url = request.url();
    requests.push(url);
    if (url === base + 'data.json') {
      reads++;
      if (options.onRead) return options.onRead(route, reads, page);
      if (options.failOnce && reads === 1) return route.fulfill({status: 503});
      return route.fulfill({json: options.snapshot || data()});
    }
    const asset = url.slice(base.length);
    if (asset === 'ticket.svg' && options.beforeTicket) await options.beforeTicket(page);
    if (url.startsWith(base) && ['index.html', 'ticket.svg', 'styles.css', 'app.js'].includes(asset)) {
      return route.fulfill({path: fileURLToPath(new URL(asset, site))});
    }
    if (options.reports && url.startsWith('https://ufajfsbgzbflhimjyvxu.supabase.co/')) return options.reports(route, request);
    if (options.reports && url.startsWith('https://challenges.cloudflare.com/')) {
      if (await options.noTurnstile?.()) return route.abort();
      return route.fulfill({contentType: 'text/javascript', body: `window.turnstile = {
        render: (box, options) => {
          window.widgets = (window.widgets || 0) + 1;
          setTimeout(() => options[${JSON.stringify(options.outcome?.() || 'callback')}]('token-' + options.action));
          return 'w';
        }, remove() {},
      };`});
    }
    refs.push(request.headers().referer);
    if (options.broken || request.resourceType() !== 'image') return route.abort();
    const size = !options.wrongSize && url.includes('pic005') ? 'width="1240" height="436"' :
      url.includes('wide') || (!options.wrongSize && url.includes('pic002')) ? 'width="1240" height="354"' : 'width="430" height="572"';
    return route.fulfill({contentType: 'image/svg+xml',
      body: '<svg xmlns="http://www.w3.org/2000/svg" ' + size + '><rect width="100%" height="100%" fill="navy"/></svg>'});
  });
  await page.goto(base + 'index.html');
  await page.locator('#loading').waitFor({state: 'hidden'});
  return {page, requests, refs};
}

async function openFilm(page, movie) {
  const button = movie ? page.getByRole('button', {name: movie, exact: true}) : page.locator('.summary button');
  await button.click();
  await page.locator('#film').waitFor();
}

async function closeFilm(page) {
  await page.keyboard.press('Escape');
  await page.locator('#film').waitFor({state: 'hidden'});
}

function filmOfferIds(page) {
  return page.locator('#film .offer').evaluateAll(nodes => nodes.map(n => n.dataset.eventId));
}

async function offerIds(page) {
  const ids = [];
  for (const movie of await page.locator('.summary button').all()) {
    await movie.click();
    ids.push(...await filmOfferIds(page));
    await closeFilm(page);
  }
  return ids;
}

test('預設封面牆，兩種版面都只在電影對話框列影城，關閉後保留篩選', async t => {
  const {page, requests} = await visit(t, {width: 390});
  const wall = page.getByRole('button', {name: '封面牆', exact: true});
  const list = page.getByRole('button', {name: '清單', exact: true});
  const movie = page.getByRole('button', {name: '星海', exact: true});
  const search = page.getByRole('searchbox');
  const cinema = page.getByLabel('影城', {exact: true});
  const day = page.getByLabel('活動日期');
  assert.equal(await wall.getAttribute('aria-pressed'), 'true');
  await search.fill('星海');
  await cinema.selectOption('vieshow');
  await day.fill(listing.start);
  for (const mode of [wall, list]) {
    await mode.click();
    assert.doesNotMatch(await page.locator('article').textContent(), /威秀|影城|甲館/);
    assert.equal(await movie.getAttribute('aria-haspopup'), 'dialog');
    assert.equal(await movie.getAttribute('aria-controls'), 'film');
    const description = await movie.evaluate(button => button.getAttribute('aria-describedby')
      .split(/\s+/).map(id => document.getElementById(id).textContent).join(' ').trim());
    assert.equal(description, '1 項海報');
    await movie.click();
    const film = page.getByRole('dialog', {name: /星海/});
    assert.ok(await film.isVisible());
    assert.match(await film.locator('#film-count').innerText(), /1 項海報/);
    assert.match(await film.locator('.offer').innerText(), /威秀影城.*台北甲館/s);
    assert.ok(await search.evaluate(input => {
      input.focus();
      return document.activeElement !== input;
    }));
    await film.getByRole('button', {name: '關閉海報清單'}).click();
    await film.waitFor({state: 'hidden'});
    assert.ok(await movie.evaluate(button => button === document.activeElement));
    assert.equal(await mode.getAttribute('aria-pressed'), 'true');
    assert.equal(await search.inputValue(), '星海');
    assert.equal(await cinema.inputValue(), 'vieshow');
    assert.equal(await day.inputValue(), listing.start);
  }
  assert.equal(requests.filter(url => url.endsWith('data.json')).length, 1);
  await page.reload();
  assert.equal(await wall.getAttribute('aria-pressed'), 'true');
});

test('電影對話框在各寬度置中，減少動態時不播放過場，點內部不關閉，點暗幕回到原位', async t => {
  const items = Array.from({length: 30}, (_, i) => ({...listing, id: 'vieshow-' + i, movie: '星海 ' + i}));
  const {page} = await visit(t, {snapshot: data(items), width: 390});
  await page.emulateMedia({reducedMotion: 'reduce'});
  const movies = page.locator('.summary button');
  const film = page.locator('#film');
  for (const [width, columns] of [[320, 3], [390, 3], [768, 5], [1440, 7]]) {
    await page.setViewportSize({width, height: 800});
    const cards = await page.locator('.summary').evaluateAll(nodes => nodes.map(n => n.getBoundingClientRect()));
    assert.equal(cards.filter(c => c.y === cards[0].y).length, columns);
    const selected = movies.nth(21);
    await selected.scrollIntoViewIfNeeded();
    const y = await page.evaluate(() => scrollY);
    assert.ok(y > 0);
    await selected.press('Enter');
    assert.ok(await film.isVisible());
    assert.equal(await film.locator('#film-title').innerText(), await selected.innerText());
    assert.equal(await film.evaluate(dialog => dialog.getAnimations().length), 0);
    assert.ok(await film.evaluate(dialog => dialog.matches(':modal') &&
      getComputedStyle(dialog, '::backdrop').backgroundColor !== 'rgba(0, 0, 0, 0)'));
    const panel = await film.boundingBox();
    assert.ok(panel.x > 0 && panel.y > 0);
    assert.ok(Math.abs(panel.x * 2 + panel.width - width) < 2);
    assert.ok(Math.abs(panel.y * 2 + panel.height - 800) < 2);
    await film.locator('#film-title').click();
    assert.ok(await film.isVisible());
    await page.mouse.move(panel.x + 10, panel.y + 25);
    await page.mouse.down();
    await page.mouse.move(2, 2);
    await page.mouse.up();
    assert.ok(await film.isVisible());
    await page.mouse.click(2, 2);
    await film.waitFor({state: 'hidden'});
    assert.equal(await page.evaluate(() => scrollY), y);
    assert.ok(await selected.evaluate(button => button === document.activeElement));
  }
});

test('從封面放大到中央，關閉動畫完成才解除背景鎖定，途中按 Enter 不會開啟明細', async t => {
  const {page} = await visit(t, {snapshot: data([listing])});
  await page.emulateMedia({reducedMotion: 'no-preference'});
  const film = page.locator('#film');
  const first = await page.locator('.summary button').evaluate(button => {
    button.click();
    const dialog = document.querySelector('#film');
    [window.motion] = dialog.getAnimations();
    return dialog.getBoundingClientRect();
  });
  await film.evaluate(dialog => Promise.all(dialog.getAnimations().map(animation => animation.finished)));
  const final = await film.boundingBox();
  assert.ok(first.width < final.width && first.height < final.height);
  assert.ok(first.x + first.width / 2 < final.x + final.width / 2);
  await film.locator('.offer').focus();
  // 停在收合中段再按第二個鍵，getAnimations 在倒放的第一格可能還列不出動畫
  await film.evaluate(dialog => dialog.addEventListener('cancel', () => {
    window.motion.pause();
    window.motion.currentTime = 140;
  }, {once: true}));
  await page.keyboard.press('Escape');
  await page.keyboard.press('Enter');
  assert.ok(await page.locator('#detail').isHidden());
  assert.ok(await film.evaluate(dialog => dialog.matches(':modal') && dialog.getAnimations().length > 0));
  await film.evaluate(dialog => {
    for (const animation of dialog.getAnimations()) animation.play();
  });
  await film.waitFor({state: 'hidden'});
});

test('關閉後立刻開另一部，上一部的關閉事件不會清除新電影的海報', async t => {
  const {page} = await visit(t, {snapshot: data([listing, events[2]])});
  await page.emulateMedia({reducedMotion: 'reduce'});
  await openFilm(page, '星海');
  await page.locator('#film').evaluate(dialog => new Promise(resolve => {
    dialog.addEventListener('close', () => resolve(), {once: true});
    dialog.querySelector('.close').click();
    document.querySelectorAll('.summary button')[1].click();
  }));
  assert.ok(await page.getByRole('dialog', {name: '八又二分之一'}).isVisible());
  assert.deepEqual(await filmOfferIds(page), [events[2].id]);
});

test('同片只列一次，空白鍵開啟海報，Esc 返回，不混入其他版本', async t => {
  const {page} = await visit(t, {snapshot: data([
    {...listing, movie: '星海 -𝟬.𝟬'},
    {...events[1], movie: '星海-0.0', gift: '夜景海報'},
    {...listing, id: 'vieshow-black', movie: '星海-0.0 黑白版'},
  ])});
  assert.deepEqual(await page.getByRole('heading', {level: 2}).allTextContents(), ['星海 -𝟬.𝟬', '星海-0.0 黑白版']);
  assert.match(await page.locator('#count').innerText(), /共 2 部電影/);
  const movie = page.getByRole('button', {name: '星海 -𝟬.𝟬', exact: true});
  const film = page.locator('#film');
  assert.ok(await film.isHidden());
  assert.equal(await page.getByRole('button', {name: /查看星海/}).count(), 0);
  await movie.press('Space');
  assert.ok(await film.isVisible());
  assert.equal(await page.getByRole('button', {name: /查看星海/}).count(), 2);
  assert.ok(await page.getByText('夜景海報', {exact: true}).isVisible());
  await closeFilm(page);
  assert.ok(await movie.evaluate(button => button === document.activeElement));
  assert.ok(await page.getByText('夜景海報', {exact: true}).isHidden());
  await openFilm(page, '星海-0.0 黑白版');
  assert.deepEqual(await filmOfferIds(page), ['vieshow-black']);
});

test('適用日與領取說明分開，分店限公告明列，未知場次不預設為 2D', async t => {
  const {page} = await visit(t, {snapshot: data([
    {...listing, venues: ['台北信義'], start: '2026-12-04', end: null, description: '12/11 開放領取，限原購票影城'},
    {...events[1], sessions: null, start: null, end: null, dates: [], venues: []},
  ])});
  await page.getByRole('button', {name: '星海', exact: true}).click();
  const rows = await page.getByRole('group', {name: listing.gift}).locator('.offer').allInnerTexts();
  assert.match(rows[0], /威秀影城.*台北信義.*適用日期.*12\/04 起，截止日待確認.*領取方式.*12\/11 開放領取/s);
  assert.match(rows[1], /場次待確認.*活動日期待確認/s);
  assert.doesNotMatch(rows[1], /2D|分店|全台|台北信義/);
  await closeFilm(page);
  await page.getByLabel('活動日期').fill('2026-12-11');
  assert.equal(await page.locator('article').count(), 0);
});

test('本機多條件搜尋不跨館配對，僅命中明載日期及完整有效區間', async t => {
  const {page, requests} = await visit(t);
  const count = async expected => assert.equal(await page.locator('article').count(), expected);
  const search = page.getByRole('searchbox');
  const day = page.getByLabel('活動日期');
  await count(4);
  await page.getByRole('button', {name: '清單', exact: true}).click();
  await openFilm(page, '銀河');
  assert.match(await page.locator('#film').innerText(), /截止日待確認/);
  await closeFilm(page);
  await openFilm(page, '曙光');
  assert.match(await page.locator('#film').innerText(), /活動日期待確認/);
  await closeFilm(page);
  await search.fill('臺北甲館 Ｉｍａｘ 星海');
  await count(1);
  await openFilm(page);
  assert.match(await page.locator('#film').innerText(), /第 2 週/);
  await closeFilm(page);
  await day.fill('2026-12-25');
  await count(0);
  assert.match(await page.locator('#prompt').innerText(), /指定日期/);
  await search.fill('星海');
  await count(1);
  await openFilm(page);
  assert.match(await page.locator('#film').innerText(), /2027\/01\/01/);
  await closeFilm(page);
  await day.fill('2026-12-26');
  await count(0);
  await day.fill('2026-12-27');
  await count(1);
  await page.getByRole('button', {name: '清除篩選'}).click();
  assert.equal(await day.inputValue(), '');
  assert.equal(await search.inputValue(), '');
  assert.ok(await search.evaluate(node => node === document.activeElement));
  await day.fill('2026-12-22');
  await count(2);
  await page.getByLabel('影城', {exact: true}).selectOption('spot');
  await count(1);
  await day.fill('2026-12-23');
  await count(1);
  await day.fill('2026-12-24');
  await count(0);
  await page.getByText('清除所有條件').click();
  await day.fill('2026-12-21');
  await count(2);
  await page.getByText('即將開始').click();
  assert.equal(await day.inputValue(), '');
  await count(1);
  await page.getByText('已結束').click();
  await count(1);
  assert.match(await page.locator('article').innerText(), /落日/);
  assert.equal(requests.filter(url => url.endsWith('/data.json')).length, 1);
  assert.ok(requests.every(url => !url.includes('IMAX') && !url.includes('%E6')));
});

test('片名搜尋忽略官網多出的空白，不更動片名原文', async t => {
  const movie = '星海 -𝟬.𝟬';
  const {page} = await visit(t, {snapshot: data([{...listing, movie}])});
  await page.getByRole('searchbox').fill('星海-0.0');
  assert.deepEqual(await page.locator('article h2').allTextContents(), [movie]);
});

test('週次以公告欄位精確比對，能組合片名、分店與場次', async t => {
  const items = [1, 7, 17, null].map(week => ({
    ...listing, id: 'vieshow-' + week, movie: '星海 -𝟬.𝟬', week,
    gift: week === null ? '第7週限定海報' : listing.gift,
  }));
  const {page} = await visit(t, {snapshot: data(items), width: 320});
  const search = page.getByRole('searchbox');
  const ids = async text => {
    await search.fill(text);
    return offerIds(page);
  };
  for (const text of ['星海 第7週', '星海第7週', '星海第七週', '第 7 週', '第７周', '第七週',
    '星海-0.0 臺北甲館 ＩＭＡＸ 第七週']) {
    assert.deepEqual(await ids(text), ['vieshow-7'], text);
  }
  assert.deepEqual(await ids('首週'), ['vieshow-1']);
  assert.deepEqual(await ids('星海首週'), ['vieshow-1']);
  assert.deepEqual(await ids('第17週'), ['vieshow-17']);
  assert.deepEqual(await ids('第十七周'), ['vieshow-17']);
  assert.deepEqual(await ids('第0週'), []);
  assert.deepEqual(await ids('第7週 第1週'), []);
  assert.match(await search.getAttribute('placeholder'), /週次/);
});

test('片名中的週年不是活動週次，仍能用完整片名查詢', async t => {
  const movie = '星海第7週年';
  const {page} = await visit(t, {snapshot: data([{...listing, movie, week: null},
    {...listing, id: 'vieshow-seven', week: 7}])});
  for (const text of [movie, '第7週年']) {
    await page.getByRole('searchbox').fill(text);
    assert.deepEqual(await page.locator('article h2').allTextContents(), [movie]);
  }
});

test('週次未填時只採用場次開頭明載的正向週次區間', async t => {
  const range = '第 3 至 4 週';
  const items = [range + '，限活動期間電影票', '不適用' + range, range + '除外', '第 4 至 3 週', null]
    .map((sessions, i) => ({...listing, id: 'vieshow-' + i, week: null, sessions, description: range}));
  items.push({...listing, sessions: range});
  const {page} = await visit(t, {snapshot: data(items)});
  for (const text of ['星海第3週', '第四週']) {
    await page.getByRole('searchbox').fill(text);
    assert.deepEqual(await offerIds(page),
      ['vieshow-0']);
  }
  await page.getByRole('searchbox').fill('第5週');
  assert.equal(await page.locator('article').count(), 0);
});

test('鍵盤開啟明細與原圖，兩次 Escape 依序回到放大鍵及原活動', async t => {
  const {page, refs} = await visit(t);
  await page.getByRole('button', {name: '星海', exact: true}).press('Enter');
  const open = page.getByRole('button', {name: /查看星海.*IMAX/});
  await open.focus();
  await page.keyboard.press('Enter');
  const detail = page.getByRole('dialog', {name: '星海'}).and(page.locator('#detail'));
  assert.ok(await detail.isVisible());
  const content = await detail.innerText();
  for (const text of ['人工核對 2026/12/22 23:59', '購買兩張', '第 2 週', '台北甲館', '圖源 威秀影城', '部分更新']) {
    assert.ok(content.includes(text), text);
  }
  const link = detail.getByRole('link');
  assert.equal(await link.getAttribute('href'), listing.url);
  assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(await link.getAttribute('target'), '_blank');
  const zoom = detail.getByRole('button', {name: '放大限量 A3 海報'});
  await page.keyboard.press('Tab');
  assert.ok(await zoom.evaluate(node => node === document.activeElement));
  await page.keyboard.press('Enter');
  assert.ok(await page.getByRole('dialog', {name: '星海 限量 A3 海報 · 威秀影城'}).isVisible());
  await page.keyboard.press('Escape');
  assert.ok(await zoom.evaluate(node => node === document.activeElement));
  await page.keyboard.press('Escape');
  assert.ok(await open.evaluate(node => node === document.activeElement));
  assert.ok(refs.length > 0 && refs.every(value => value === undefined));
});

test('台北跨午夜切換已結束，過兩小時顯示延遲，失敗與無活動分開', async t => {
  const snapshot = data();
  snapshot.sources[0].status = 'error';
  const {page} = await visit(t, {snapshot});
  assert.equal(await page.locator('#stale').isVisible(), false);
  await page.clock.fastForward(60000);
  assert.equal(await page.locator('article').count(), 4);
  await page.getByText('已結束').click();
  assert.equal(await page.locator('article').count(), 2);
  await page.clock.fastForward(7200000);
  assert.ok(await page.locator('#stale').isVisible());
  await page.locator('#status').click();
  const records = await page.locator('#source-list').innerText();
  for (const text of ['更新失敗', '部分更新', '上次完整更新', '尚無完整更新紀錄']) assert.ok(records.includes(text));
});

test('停止同步的影城另外標示，不計入待更新', async t => {
  const snapshot = data();
  snapshot.sources[1].status = 'stopped';
  const {page} = await visit(t, {snapshot});
  assert.equal(await page.locator('#sources-label').innerText(), '資料來源');
  await page.locator('#status').click();
  const record = await page.locator('#source-list li').filter({hasText: '威秀影城'}).innerText();
  assert.ok(record.includes('已停止同步') && record.includes('請直接查看官網'));
});

for (const width of [320, 390, 1440]) {
  test(width + ' 像素寬時，先繪製讀取畫面再顯示活動不會推移頁尾與狀態', async t => {
    const {page} = await visit(t, {width, onRead: async (route, _reads, tab) => {
      await tab.locator('#loading').waitFor();
      await tab.evaluate(() => new Promise(resolve => {
        const observer = new PerformanceObserver(list => {
          if (!list.getEntriesByName('first-contentful-paint').length) return;
          observer.disconnect();
          resolve();
        });
        observer.observe({type: 'paint', buffered: true});
      }));
      return route.fulfill({json: data()});
    }});
    assert.equal(await page.locator('article').count(), 4);
    assert.ok(await page.locator('footer').isVisible());
    assert.ok(await page.locator('#status').isVisible());
    const shifts = await page.evaluate(async () => {
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const observer = new PerformanceObserver(() => {});
      observer.observe({type: 'layout-shift', buffered: true});
      const entries = observer.takeRecords();
      observer.disconnect();
      return entries.filter(e => !e.hadRecentInput).map(e => [e.value, e.sources.map(s => s.node?.tagName)]);
    });
    assert.deepEqual(shifts, []);
  });
}

test('手機缺圖時，網站圖示載入前後的提示文字位置固定', async t => {
  let top;
  const {page} = await visit(t, {width: 320, snapshot: data([events[4]]), beforeTicket: async tab => {
    const hint = tab.getByText('暫無海報圖', {exact: true});
    await hint.waitFor();
    top ??= (await hint.boundingBox()).y;
  }});
  await page.locator('article img').evaluate(img => img.decode());
  assert.equal((await page.getByText('暫無海報圖', {exact: true}).boundingBox()).y, top);
});

test('空資料仍可從原始公告核對，首次網路失敗可重試', async t => {
  const {page} = await visit(t, {snapshot: data([]), failOnce: true});
  assert.ok(await page.getByText('暫時讀不到海報資訊').isVisible());
  assert.equal(await page.locator('#periods button:disabled').count(), 3);
  assert.ok(await page.locator('footer').isVisible());
  await page.getByText('重新載入').click();
  await page.getByText('目前沒有近期活動').waitFor();
  assert.equal(await page.locator('#periods button:enabled').count(), 3);
  assert.ok(await page.locator('footer').isVisible());
  await page.getByText('查看資料來源').click();
  assert.equal(await page.locator('#source-list a').count(), 2);
});

test('配色預設跟隨系統，電影對話框一併切換，手動選擇保留查詢及下次開啟的配色', async t => {
  const {page, requests} = await visit(t, {width: 320});
  const scheme = () => page.evaluate(() => getComputedStyle(document.documentElement).colorScheme);
  await page.emulateMedia({colorScheme: 'light'});
  assert.equal(await scheme(), 'light');
  await page.getByRole('searchbox').fill('星海');
  await openFilm(page);
  const paper = () => page.locator('#film').evaluate(el => getComputedStyle(el).backgroundColor);
  const light = await paper();
  await page.emulateMedia({colorScheme: 'dark'});
  await page.locator('#theme[aria-label="切換至淺色模式"]').waitFor();
  assert.equal(await scheme(), 'dark');
  assert.notEqual(await paper(), light);
  assert.ok(await page.locator('#film').isVisible());
  await closeFilm(page);
  await page.getByRole('button', {name: '切換至淺色模式'}).click();
  assert.equal(await page.getByRole('searchbox').inputValue(), '星海');
  await openFilm(page);
  assert.equal(await paper(), light);
  assert.equal(requests.filter(url => url.endsWith('data.json')).length, 1);
  await page.reload();
  const dark = page.getByRole('button', {name: '切換至深色模式'});
  await dark.focus();
  await page.keyboard.press('Enter');
  assert.equal(await scheme(), 'dark');
  await page.emulateMedia({colorScheme: 'light'});
  await dark.waitFor();
  assert.equal(await scheme(), 'light');
});

test('窄版篩選欄容得下搜尋提示與選中的完整影城名', async t => {
  const {page} = await visit(t);
  await page.getByLabel('影城', {exact: true}).selectOption('spot');
  for (const width of [320, 371, 390, 701, 768, 860]) {
    await page.setViewportSize({width, height: 700});
    const clipped = await page.locator('#query, #cinema-filter').evaluateAll(fields => fields.filter(field => {
      const style = getComputedStyle(field);
      const measure = document.createElement('canvas').getContext('2d');
      measure.font = style.fontSize + ' ' + style.fontFamily;
      const label = field.placeholder || field.selectedOptions[0].text;
      const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
      return measure.measureText(label).width + padding > field.getBoundingClientRect().width;
    }).map(field => field.id));
    assert.deepEqual(clipped, [], String(width));
  }
});

test('瀏覽器拒絕儲存偏好時仍可切換配色和搜尋', async t => {
  const {page} = await visit(t);
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', {get() { throw new Error('禁止存取'); }});
  });
  await page.emulateMedia({colorScheme: 'light'});
  await page.reload();
  await page.getByRole('button', {name: '切換至深色模式'}).click();
  await page.getByRole('button', {name: '切換至淺色模式'}).waitFor();
  await page.getByRole('searchbox').fill('星海');
  assert.equal(await page.locator('article').count(), 1);
});

test('儲存的配色值無效時仍跟隨系統', async t => {
  const {page} = await visit(t);
  await page.evaluate(() => localStorage.setItem('cinema-posters-theme', 'unknown'));
  await page.emulateMedia({colorScheme: 'dark'});
  await page.reload();
  await page.getByRole('button', {name: '切換至淺色模式'}).waitFor();
  await page.emulateMedia({colorScheme: 'light'});
  await page.getByRole('button', {name: '切換至深色模式'}).waitFor();
});

test('沙粒吹一陣後停止，減少動態時完全不出現', async t => {
  const {page} = await visit(t);
  const drawn = () => page.locator('header .wind').evaluate(canvas =>
    canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some(value => value > 0));
  await page.emulateMedia({reducedMotion: 'no-preference'});
  await page.locator('#theme').click();
  await page.clock.runFor(600);
  assert.ok(await drawn());
  await page.clock.runFor(8000);
  assert.ok(!await drawn());
  await page.emulateMedia({reducedMotion: 'reduce'});
  await page.locator('#theme').click();
  await page.clock.runFor(600);
  assert.ok(!await drawn());
});

test('飄沙途中再次觸發不會中斷，縮小視窗後不殘留沙粒，開電影時標題列也有飄沙', async t => {
  const {page} = await visit(t);
  const drawn = area => page.locator(area + ' .wind').evaluate(canvas =>
    canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some(value => value > 0));
  await page.setViewportSize({width: 1440, height: 800});
  await page.emulateMedia({reducedMotion: 'no-preference'});
  await page.locator('#theme').click();
  await page.clock.runFor(600);
  // 在同一段程式觸發並檢查，避免下一格補畫蓋過中斷
  assert.ok(await page.locator('header .wind').evaluate(canvas => {
    document.querySelector('#theme').click();
    return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some(value => value > 0);
  }));
  await page.setViewportSize({width: 390, height: 800});
  await page.clock.runFor(8000);
  assert.ok(!await drawn('header'));
  await page.locator('.summary button').first().click();
  await page.clock.runFor(500);
  assert.ok(await drawn('#film'));
});

test('壞圖與無圖時保留電影、條件和原文入口', async t => {
  const {page} = await visit(t, {snapshot: data([
    listing, {...events[2], movie: listing.movie, imageKind: 'movie'}, events[4],
  ]), broken: true});
  await page.getByText('圖片暫時無法載入').waitFor();
  assert.ok(await page.getByText('暫無海報圖').isVisible());
  await openFilm(page, '星海');
  await page.getByRole('button', {name: /查看星海.*威秀/}).click();
  await page.locator('#preview').getByText('圖片暫時無法載入').waitFor();
  assert.equal(await page.locator('#official').getAttribute('href'), listing.url);
  assert.match(await page.locator('#conditions').innerText(), /15:00/);
});

test('公告純文字呈現，錯誤協定、帳密、內網、跨來源圖片和外部連結都不啟用', async t => {
  const payload = '<img src=x onerror="window.ran=true">';
  const invalid = ['javascript:alert(1)', 'data:text/html,bad', 'https://www.vscinemas.com.tw.bad.example/x',
    'https://www.vscinemas.com.tw:444/x', 'https://user@www.vscinemas.com.tw/x',
    'https://127.0.0.1/x', 'https://www.spot-hs.org.tw/x', 'https://www.vscinemas.com.tw/%0a'];
  const snapshot = data(invalid.map((url, i) => ({
    ...listing, id: 'vieshow-invalid-' + i, movie: payload, gift: payload, description: payload, image: url, url,
  })));
  snapshot.sources[0].url = invalid[0];
  const {page, requests} = await visit(t, {snapshot});
  assert.equal(await page.locator('article').count(), 1);
  await openFilm(page);
  assert.equal(await page.getByRole('button', {name: /查看<img/}).count(), invalid.length);
  assert.equal(await page.locator('.poster').count(), 0);
  for (const button of await page.getByRole('button', {name: /查看<img/}).all()) {
    await button.click();
    assert.ok(await page.locator('#official').isHidden());
    assert.ok((await page.locator('#conditions').innerText()).includes(payload));
    await page.keyboard.press('Escape');
  }
  await closeFilm(page);
  await page.locator('#status').click();
  assert.equal(await page.locator('#source-list a').count(), 1);
  const reports = 'https://ufajfsbgzbflhimjyvxu.supabase.co/functions/v1/reports?event=vieshow-invalid-';
  assert.ok(requests.every(url => (url.startsWith(base) && !url.endsWith('/x')) || url.startsWith(reports)));
  assert.equal(await page.evaluate(() => window.ran), undefined);
});

test('錯誤資料不得混充無活動或顯示不可信場次', async t => {
  for (const invalid of [{week: -1}, {end: '2026-02-30'}, {start: '2026-12-23'},
    {venues: '非清單'}, {movie: '影'.repeat(241)}, {dates: ['2026-12-31']}, {source: '__proto__'}]) {
    const {page} = await visit(t, {snapshot: data([{...listing, ...invalid}])});
    assert.ok(await page.getByText('暫時讀不到海報資訊').isVisible());
    assert.equal(await page.locator('article').count(), 0);
  }
});

test('清單、來源和長片名明細於各寬度均無橫向溢位，按需載圖', async t => {
  const longTitle = '某個有很長片名的電影 IMAX 4K 重新上映版';
  const items = Array.from({length: 35}, (_, i) => ({
    ...listing, id: 'vieshow-' + i, movie: longTitle, image: listing.image + '?i=' + i, imageKind: i ? 'gift' : 'movie',
  }));
  const {page, refs} = await visit(t, {snapshot: data(items), width: 390});
  await page.locator('article:first-child img.poster[src]').evaluate(img => img.decode());
  assert.ok(refs.length > 0 && refs.length <= 5, '手機不應預載整頁圖片');
  for (const width of [320, 390, 768, 1440]) {
    await page.setViewportSize({width, height: 800});
    await openFilm(page);
    assert.equal(await page.getByRole('button', {name: /查看某個/}).count(), 35);
    const fits = selector => page.locator(selector).evaluateAll(nodes => nodes.length && nodes.every(node => node.scrollWidth <= node.clientWidth));
    assert.ok(await fits('html'), String(width));
    assert.ok(await fits('#film .dialog-content'), String(width));
    assert.ok(await fits('.offer:first-of-type'), String(width));
    await page.getByRole('button', {name: /查看某個/}).first().click();
    assert.ok(await fits('#detail .dialog-content'));
    assert.equal(await page.locator('#movie').textContent(), longTitle);
    await page.keyboard.press('Escape');
    await closeFilm(page);
    await page.locator('#status').click();
    assert.ok(await fits('#sources .dialog-content'));
    await page.keyboard.press('Escape');
  }
});

test('手機切換活動回到明細頂端，獨立橫幅海報可看原尺寸', async t => {
  const picture = 'https://www.spot-hs.org.tw/wide-poster.jpg';
  const fixture = {...events[2], movie: '東京教父', image: picture, description: '放映後憑票領取'.repeat(50)};
  const {page} = await visit(t, {snapshot: data([fixture, listing]), width: 390});
  await openFilm(page, '東京教父');
  await page.getByRole('button', {name: /查看東京教父/}).click();
  await page.locator('#preview').getByRole('button', {name: '放大限量 A3 海報'}).click();
  const photo = page.locator('#photo img');
  await photo.evaluate(img => img.decode());
  assert.equal(await photo.getAttribute('src'), picture);
  assert.ok(await photo.evaluate(img => img.getBoundingClientRect().width >= img.naturalWidth));
  await page.keyboard.press('Escape');
  await page.locator('#official').scrollIntoViewIfNeeded();
  const scroll = () => page.locator('#detail .dialog-content').evaluate(node => node.scrollTop);
  assert.ok(await scroll() > 0);
  await page.keyboard.press('Escape');
  await closeFilm(page);
  await openFilm(page, '星海');
  await page.getByRole('button', {name: /查看星海/}).click();
  assert.equal(await scroll(), 0);
});

test('電影列只讀主視覺，跨館篩選不換圖，展開才載入贈品圖樣', async t => {
  const second = {...events[1], gift: '夜景海報', image: listing.image + '?night', imageKind: 'gift'};
  const film = {...events[2], movie: '星 海', imageKind: 'movie', image: 'https://www.spot-hs.org.tw/movie/film.jpg'};
  const {page, requests} = await visit(t, {snapshot: data([listing, second, film]), width: 390});
  const movie = page.locator('article');
  const cover = movie.locator('.summary img.poster[src]');
  await cover.evaluate(img => img.decode());
  assert.equal(await cover.getAttribute('src'), film.image);
  await page.locator('#cinema-filter').selectOption('vieshow');
  assert.match(await movie.innerText(), /2 項海報/);
  assert.doesNotMatch(await movie.innerText(), /威秀|光點華山|限量 A3 海報|夜景海報/);
  await cover.evaluate(img => img.decode());
  assert.equal(await cover.getAttribute('src'), film.image);
  assert.ok(!requests.includes(listing.image) && !requests.includes(second.image));
  await movie.getByRole('button', {name: '星海'}).click();
  assert.equal(await page.locator('#film .gift img.poster').first().getAttribute('data-src'), listing.image);
  const night = page.getByRole('group', {name: '夜景海報'});
  await night.scrollIntoViewIfNeeded();
  await night.locator('img.poster[src]').evaluate(img => img.decode());
  assert.equal(await night.locator('img').getAttribute('src'), second.image);
  assert.match(await night.innerText(), /圖源 威秀影城/);
});

test('只有活動、贈品、不同版本或不合法的電影圖時，收合列不借用圖片', async t => {
  const items = [
    listing,
    {...events[1], imageKind: 'announcement', image: listing.image + '?event'},
    {...listing, id: 'vieshow-bad', imageKind: 'movie', image: 'https://www.spot-hs.org.tw/wrong.jpg'},
    {...listing, id: 'vieshow-other', movie: '星海 黑白版', imageKind: 'movie', image: listing.image + '?bw'},
  ];
  const {page, requests} = await visit(t, {snapshot: data(items)});
  const row = page.locator('article').filter({has: page.getByRole('heading', {name: '星海', exact: true})});
  assert.ok(await row.getByText('暫無海報圖').isVisible());
  assert.equal(await row.locator('.poster').count(), 0);
  await page.locator('article .poster[src]').last().evaluate(img => img.decode());
  assert.deepEqual(requests.filter(url => !url.startsWith(base)), [items[3].image]);
});

test('館慶電影拼圖僅展示該片，片名、網址或尺寸改變就停用', async t => {
  const film = {...events[2], imageKind: 'movie', movie: '裸體午餐',
    image: 'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic005.jpg'};
  const {page} = await visit(t, {snapshot: data([
    film, {...film, id: 'spot-other', movie: '片名有變'},
    {...film, id: 'spot-new', movie: '遮蔽的天空', image: film.image + '?new'},
  ])});
  const image = page.locator('.summary .crop img[src]');
  await image.evaluate(img => img.decode());
  assert.equal(await page.locator('.summary .poster').count(), 1);
  assert.ok(await image.evaluate(img => {
    const frame = img.parentElement.getBoundingClientRect();
    const box = img.getBoundingClientRect();
    const scale = box.width / img.naturalWidth;
    return Math.abs((frame.x - box.x) / scale - 641) < 1 && Math.abs(frame.width / scale - 274) < 1;
  }));
  const changed = await visit(t, {snapshot: data([film]), wrongSize: true});
  await changed.page.getByText('圖樣待確認').waitFor();
  assert.equal(await changed.page.locator('.poster').count(), 0);
});

test('手機點海報項數即可展開，長片名與場次不截字，適用日期完整列出', async t => {
  const dates = ['2026-12-22', '2026-12-24', '2026-12-25', '2026-12-28', '2026-12-31'];
  const {page} = await visit(t, {width: 320, snapshot: data([{
    ...listing, movie: '星海'.repeat(35), end: dates.at(-1), dates, sessions: 'INFINITY VISION 4DX 3D 特別場，限指定套票',
    venues: ['信義', '南港', '台中', '台南', '高雄'],
  }])});
  const count = page.getByText('1 項海報', {exact: true});
  await count.scrollIntoViewIfNeeded();
  const box = await count.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  const offer = page.getByRole('button', {name: /查看星海/});
  assert.ok(await offer.isVisible());
  assert.match(await offer.innerText(), /查看 5 間分店.*12\/22、12\/24、12\/25、12\/28、12\/31/s);
  assert.ok(await page.locator('article :is(h2, button), #film .offer').evaluateAll(nodes => nodes.every(el =>
    el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight)));
  await offer.click();
  assert.match(await page.locator('#conditions').innerText(), /信義、南港、台中、台南、高雄/);
});

test('手機僅在圖片進入畫面後讀圖，捲動後仍能看見名稱及原圖', async t => {
  const items = Array.from({length: 12}, (_, i) => ({
    ...listing, id: 'vieshow-' + i, movie: '星海 ' + i, image: listing.image + '?i=' + i, imageKind: 'movie',
  }));
  const {page} = await visit(t, {snapshot: data(items), width: 390});
  const images = page.locator('article .poster');
  await page.locator('article:first-child img.poster[src]').evaluate(img => img.decode());
  assert.ok(await images.evaluateAll(nodes => nodes.every(img =>
    img.getBoundingClientRect().top <= innerHeight || !img.hasAttribute('src'))));
  assert.ok(await page.getByRole('heading', {name: '星海 0'}).isVisible());
  await images.last().scrollIntoViewIfNeeded();
  await page.waitForFunction(() => document.querySelector('article:last-child .poster').naturalWidth > 0);
  assert.equal(await images.last().getAttribute('src'), items.at(-1).image);
});

const showtimes = {...spot, id: 'showtimes', name: '秀泰影城', url: 'https://www.showtimes.com.tw/'};
const show = {...listing, source: showtimes.id, url: showtimes.url, imageKind: 'gift',
  image: 'https://assets.showtimes.com.tw/star.jpg'};

test('秀泰特別場封面即使標成電影圖也不直接使用，一般版和黑白版各有獨立封面', async t => {
  const snapshot = data([
    {...show, id: 'showtimes-event', sessions: '聖誕跑趴場，2D', imageKind: 'movie'},
    {...listing, movie: '哥吉拉-0.0'},
    {...events[1], movie: '哥吉拉-0.0', sessions: '黑白版 2D'},
  ]);
  snapshot.sources.push({...showtimes, count: 1});
  const {page, requests} = await visit(t, {snapshot});
  const images = page.locator('.summary .poster');
  assert.equal(await images.count(), 2);
  const urls = await images.evaluateAll(nodes => nodes.map(i => i.dataset.src));
  assert.equal(new Set(urls).size, 2);
  assert.ok(urls.every(url => url.startsWith('https://assets.showtimes.com.tw/images/')));
  assert.ok(!requests.includes(show.image));
});

test('同名海報集中比較各影城，4DX、IMAX 和 2D 的日期及公告不交叉', async t => {
  const snapshot = data([
    {...listing, gift: '星空版 A3 海報'},
    {...show, id: 'showtimes-star', venues: [], gift: '星空版A3海報', sessions: '4DX 3D 特別場',
      start: '2026-12-24', end: '2026-12-24'},
    {...events[1], gift: '夜景海報'},
  ]);
  snapshot.sources.push({...showtimes, count: 1});
  const {page} = await visit(t, {snapshot});
  await page.getByRole('button', {name: '星海', exact: true}).click();
  assert.deepEqual(await page.getByRole('heading', {level: 3}).allTextContents(), ['星空版 A3 海報', '夜景海報']);
  const stars = page.getByRole('group', {name: '星空版 A3 海報'});
  const rows = await stars.locator('.offer').allInnerTexts();
  assert.equal(rows.length, 2);
  assert.match(rows[0], /威秀影城.*IMAX 15:00 場.*12\/22/s);
  assert.doesNotMatch(rows[0], /秀泰|4DX|12\/24/);
  assert.match(rows[1], /秀泰影城.*4DX 3D 特別場.*12\/24/s);
  assert.doesNotMatch(rows[1], /威秀|IMAX|12\/22|分店/);
  const night = page.getByRole('group', {name: '夜景海報'});
  assert.match(await night.innerText(), /威秀影城.*數位 2D 特別場.*12\/25.*12\/27.*2027\/01\/01/s);
  await stars.getByRole('button', {name: /秀泰影城/}).click();
  assert.equal(await page.locator('#official').getAttribute('href'), showtimes.url);
  assert.equal(await page.locator('#gift').innerText(), '星空版A3海報');
  assert.doesNotMatch(await page.locator('#conditions').innerText(), /分店/);
  await page.keyboard.press('Escape');
  await closeFilm(page);
  await page.getByLabel('影城', {exact: true}).selectOption('showtimes');
  await page.getByLabel('活動日期').fill(listing.start);
  assert.ok(await page.getByText('找不到符合的活動').isVisible());
});

test('未篩選先看威秀與秀泰有日期和電影主視覺的不同電影，篩選後依日期保留同片各場', async t => {
  const items = [
    {...events[2], start: '2026-12-23'},
    {...listing, id: 'vieshow-empty', movie: '未定', start: null, end: null},
    {...listing, id: 'vieshow-unsafe', movie: '日光', image: 'https://example.test/photo.jpg'},
    {...listing, start: '2026-12-24', end: '2026-12-24'},
    {...show, id: 'showtimes-a', start: '2026-12-25', end: '2026-12-25'},
    {...show, id: 'showtimes-b', start: '2026-12-26', end: '2026-12-26'},
    {...show, id: 'showtimes-c', movie: '月光', start: '2026-12-27', end: '2026-12-27'},
  ];
  const snapshot = data(items.map(e => ({...e, imageKind: 'movie'})));
  snapshot.sources.push({...showtimes, count: 3});
  const {page} = await visit(t, {snapshot});
  await page.getByRole('button', {name: '清單', exact: true}).click();
  const ids = () => offerIds(page);
  assert.deepEqual(await ids(), ['vieshow-a', 'showtimes-a', 'showtimes-b', 'showtimes-c',
    'spot-c', 'vieshow-unsafe', 'vieshow-empty']);
  assert.deepEqual(await page.locator('#cinema-filter option').evaluateAll(nodes => nodes.map(n => n.value)),
    ['', 'vieshow', 'showtimes', 'spot']);
  await page.getByRole('searchbox').fill('海報');
  const upcoming = ['spot-c', 'vieshow-a', 'showtimes-a', 'showtimes-b', 'showtimes-c'];
  assert.deepEqual(await ids(), ['vieshow-unsafe', ...upcoming, 'vieshow-empty']);
  await page.getByRole('searchbox').fill('');
  await page.getByText('即將開始').click();
  assert.deepEqual(await ids(), upcoming);
  await page.getByText('近期活動').click();
  await page.locator('#cinema-filter').selectOption('showtimes');
  assert.deepEqual(await ids(), upcoming.slice(2));
});

test('首頁優先順序只影響電影列，展開仍按適用日排序並提示未確認的款名', async t => {
  const snapshot = data([
    {...listing, start: '2026-12-28', end: '2026-12-30'},
    {...events[2], movie: '星海'},
  ]);
  const {page} = await visit(t, {snapshot});
  await openFilm(page);
  assert.deepEqual(await filmOfferIds(page), ['spot-c', 'vieshow-a']);
  assert.match(await page.locator('#film').innerText(), /款名待確認/);
});

test('秀泰只有同片時優先挑威秀另一部電影，指定日期後不再優先', async t => {
  const snapshot = data([
    {...events[2], start: listing.start, end: listing.end},
    listing,
    {...show, id: 'showtimes-only'},
    {...events[1], movie: '晴空'},
  ].map(e => ({...e, imageKind: 'movie'})));
  snapshot.sources.push({...showtimes, count: 1});
  const {page} = await visit(t, {snapshot});
  const films = () => page.locator('article h2').allTextContents();
  assert.deepEqual(await films(), ['晴空', '星海', '八又二分之一']);
  await page.getByLabel('活動日期').fill(listing.start);
  assert.deepEqual(await films(), ['八又二分之一', '星海']);
});

test('首頁每部電影只列一次，同片換週及分館仍可查到全部場次', async t => {
  const items = ['星海', '星海', '星海', '月影', '銀河', '曙光'].map((movie, i) => ({
    ...listing, id: 'vieshow-m' + i, movie, week: i + 1, venues: ['分館 ' + i],
  }));
  const {page} = await visit(t, {snapshot: data(items)});
  const labels = await page.locator('article h2').allTextContents();
  assert.deepEqual(labels, ['星海', '月影', '銀河', '曙光']);
  await page.getByRole('button', {name: '清單', exact: true}).click();
  assert.equal((await offerIds(page)).length, items.length);
  await page.getByRole('searchbox').fill('星海');
  assert.equal(await page.locator('article').count(), 1);
  assert.deepEqual(await offerIds(page), ['vieshow-m0', 'vieshow-m1', 'vieshow-m2']);
  await page.getByRole('searchbox').fill('星海 分館 2');
  await openFilm(page);
  assert.match(await page.locator('#film').innerText(), /第 3 週/);
});

test('跨午夜關閉電影對話框才更新，同片仍有其他場次時焦點回到同一部', async t => {
  const {page} = await visit(t);
  const movie = page.getByRole('button', {name: '星海', exact: true});
  await movie.press('Enter');
  const close = page.getByRole('button', {name: '關閉海報清單'});
  assert.ok(await close.evaluate(el => el === document.activeElement));
  await page.clock.fastForward(60_000);
  assert.equal(await page.locator('#count').innerText(), '共 4 部電影 · 5 筆活動');
  assert.ok(await close.evaluate(el => el === document.activeElement));
  await page.keyboard.press('Enter');
  await page.getByText('共 4 部電影 · 4 筆活動').waitFor();
  assert.ok(await movie.evaluate(el => el === document.activeElement));
  await movie.press('Enter');
  assert.deepEqual(await filmOfferIds(page), [events[1].id]);
});

for (const remaining of [true, false]) {
  test('台北跨午夜依序關閉明細和電影，鍵盤焦點回到' + (remaining ? '同一電影' : '結果筆數'), async t => {
    const {page} = await visit(t, {snapshot: data([listing, events[2]])});
    const movie = page.getByRole('button', {name: remaining ? '八又二分之一' : '星海', exact: true});
    await movie.click();
    const opener = page.locator('#film .offer');
    await opener.press('Enter');
    await page.clock.fastForward(60_000);
    assert.ok(await page.locator('#detail').isVisible());
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#count').innerText(), '共 2 部電影 · 2 筆活動');
    assert.ok(await opener.evaluate(el => el === document.activeElement));
    await closeFilm(page);
    await page.getByText('共 1 部電影 · 1 筆活動').waitFor();
    const target = remaining ? movie : page.locator('#count');
    assert.ok(await target.evaluate(el => el === document.activeElement));
  });
}

test('重新整理期間打開電影與明細，關閉最後一層才套用已收到的資料', async t => {
  let resume;
  const pending = new Promise(resolve => { resume = resolve; });
  const {page} = await visit(t, {
    onRead: async (route, reads) => {
      if (reads === 1) return route.fulfill({json: data([events[1], events[2]])});
      await pending;
      return route.fulfill({json: {...data([events[2]]), generatedAt: '2026-12-22T18:00:00Z'}});
    },
  });
  await page.clock.fastForward(7_300_000);
  await page.getByRole('button', {name: '重新整理'}).click();
  await page.getByRole('button', {name: '星海', exact: true}).click();
  await page.getByRole('button', {name: /查看星海/}).click();
  const received = page.waitForResponse(base + 'data.json');
  resume();
  await (await received).finished();
  await page.mouse.click(2, 2);
  await page.locator('#detail').waitFor({state: 'hidden'});
  assert.equal(await page.locator('#count').innerText(), '共 2 部電影 · 2 筆活動');
  assert.ok(await page.locator('#film .offer').evaluate(el => el === document.activeElement));
  await closeFilm(page);
  await page.getByText('共 1 部電影 · 1 筆活動').waitFor();
  assert.ok(await page.locator('#count').evaluate(el => el === document.activeElement));
});

test('資料過期可手動重新整理，失敗保留可查資料，成功延續篩選條件', async t => {
  const updated = data([{...events[1], gift: '更新後的海報'}]);
  updated.generatedAt = '2026-12-22T18:00:00Z';
  const {page, requests} = await visit(t, {
    onRead: (route, reads) => reads === 2 ? route.fulfill({status: 503}) :
      route.fulfill({json: reads === 1 ? data() : updated}),
  });
  const reads = () => requests.filter(url => url === base + 'data.json').length;
  const refresh = page.getByRole('button', {name: '重新整理'});
  assert.ok(await refresh.isHidden());
  await page.getByRole('searchbox').fill('星海');
  await page.getByLabel('影城', {exact: true}).selectOption('vieshow');
  await page.getByLabel('活動日期').fill('2026-12-25');
  await openFilm(page);
  await page.clock.fastForward(7_300_000);
  await closeFilm(page);
  assert.equal(reads(), 1);
  assert.ok(await refresh.isVisible());
  await refresh.click();
  await page.getByText(/重新整理失敗/).waitFor();
  await openFilm(page);
  assert.match(await page.locator('#film').innerText(), /限量 A3 海報/);
  await closeFilm(page);
  await refresh.click();
  await refresh.waitFor({state: 'hidden'});
  await openFilm(page);
  await page.getByRole('heading', {name: '更新後的海報'}).waitFor();
  await closeFilm(page);
  assert.equal(await page.getByRole('searchbox').inputValue(), '星海');
  assert.equal(await page.getByLabel('活動日期').inputValue(), '2026-12-25');
  assert.equal(await page.getByLabel('影城', {exact: true}).inputValue(), 'vieshow');
  assert.equal(await page.locator('#cinema-filter option').count(), 3);
  await page.clock.fastForward(7_300_000);
  assert.ok(await refresh.isVisible());
  assert.equal(reads(), 3);
});

test('重複點擊只送一次更新請求，較舊的快照不能覆蓋現有資料', async t => {
  let resume;
  const pending = new Promise(resolve => { resume = resolve; });
  const {page, requests} = await visit(t, {
    onRead: async (route, reads) => {
      if (reads === 1) return route.fulfill({json: data()});
      await pending;
      return route.fulfill({json: {...data([]), generatedAt: '2026-12-22T14:00:00Z'}});
    },
  });
  await page.clock.fastForward(7_300_000);
  const refresh = page.getByRole('button', {name: '重新整理'});
  const sent = page.waitForRequest(base + 'data.json');
  await refresh.evaluate(button => {
    button.click();
    button.click();
  });
  await sent;
  assert.ok(await refresh.isDisabled());
  resume();
  await page.getByText(/尚無較新資料/).waitFor();
  assert.ok(await refresh.isEnabled());
  await openFilm(page, '星海');
  assert.match(await page.locator('#film').innerText(), /限量 A3 海報/);
  assert.equal(requests.filter(url => url === base + 'data.json').length, 2);
});

test('台鋁與光點台北各自只用自家官方圖，純圖清單顯示人工核對界線', async t => {
  const items = [
    {id: 'mld', name: 'MLD 台鋁影城', url: 'https://mldcinema.com.tw/topicList.php'},
    {id: 'taipei', name: '光點台北', url: 'https://www.spot.org.tw/news_events/news.html'},
  ];
  const snapshot = {
    version: 1, generatedAt: now,
    sources: items.map(item => ({...item, lastSuccessAt: now, status: 'ok', count: 1})),
    events: items.map(item => ({
      ...listing, id: item.id + '-example', movie: item.name + '電影', source: item.id,
      url: item.url, image: new URL('/example.jpg', item.url).href,
      origin: item.id === 'taipei' ? 'verified' : 'automatic',
    })),
  };
  const {page} = await visit(t, {snapshot});
  for (const source of items) {
    await page.locator('#cinema-filter').selectOption(source.id);
    await openFilm(page);
    await page.getByRole('button', {name: /查看.*電影，/}).click();
    assert.equal(await page.locator('#official').getAttribute('href'), source.url);
    assert.equal(await page.locator('#preview img').getAttribute('src'), new URL('/example.jpg', source.url).href);
    await page.keyboard.press('Escape');
    await closeFilm(page);
  }
  await page.locator('#status').click();
  assert.match(await page.locator('#source-list').innerText(), /僅比對圖文清單/);
});

test('更新按鈕的無障礙名稱包含畫面上的日期及完整影城狀態', async t => {
  const {page} = await visit(t, {width: 390});
  const status = page.locator('#status');
  const label = () => status.evaluate(btn => btn.innerText.trim().replace(/\s+/g, ' '));
  const check = async () => assert.equal(await page.getByRole('button', {name: await label(), exact: true}).count(), 1);
  assert.match(await label(), /1 家影城待更新/);
  await check();
  await page.clock.fastForward(7260000);
  assert.match(await label(), /2 家影城待更新/);
  await check();
});

test('放大後可按 Tab 進入有名稱的捲動區域並用方向鍵看完整圖片', async t => {
  const {page} = await visit(t, {width: 390, snapshot: data([{...listing, image: 'https://www.unicornpopcorn.com.tw/wide.jpg'}])});
  await openFilm(page);
  await page.getByRole('button', {name: /查看星海/}).click();
  await page.locator('#preview button').click();
  await page.locator('#photo img').evaluate(img => img.decode());
  const region = page.getByRole('region', {name: '星海 限量 A3 海報 · 威秀影城'});
  assert.equal(await region.count(), 1);
  await page.keyboard.press('Tab');
  assert.ok(await region.evaluate(el => document.activeElement === el));
  await region.evaluate(el => { el.scrollLeft = 0; });
  await page.keyboard.press('ArrowRight');
  await page.waitForFunction(() => document.querySelector('#photo .dialog-content').scrollLeft > 0);
  await page.keyboard.press('Escape');
  assert.ok(await page.locator('#preview button').evaluate(el => document.activeElement === el));
});

test('手機放大圖片時長片名保留完整讀屏名稱，不擠掉圖片與關閉鍵', async t => {
  const movie = '星海'.repeat(120);
  const {page} = await visit(t, {width: 320, snapshot: data([{...listing, movie}])});
  await openFilm(page);
  await page.locator('.offer').click();
  await page.locator('#preview button').click();
  const region = page.getByRole('region', {name: movie + ' 限量 A3 海報 · 威秀影城', exact: true});
  for (const [width, height] of [[320, 568], [568, 320]]) {
    await page.setViewportSize({width, height});
    assert.ok(await region.evaluate(el => el.clientHeight >= innerHeight / 2));
    const close = await page.getByRole('button', {name: '關閉大圖'}).boundingBox();
    assert.ok(close.y >= 0 && close.y + close.height <= height);
  }
});

test('更新新增斗六與嘉義，同片分館日期分開，禁止借用別館圖址和連結', async t => {
  const before = data([events[1]]);
  const after = structuredClone(before);
  after.generatedAt = '2026-12-22T18:00:00Z';
  for (const [source, name, host, day] of [
    ['uch', '環球中華影城', 'www.uch-movies.tw', '2026-12-25'],
    ['chiayi', '嘉年華影城', 'www.3d-movies.tw', '2026-12-26'],
  ]) {
    const url = 'https://' + host;
    after.sources.push({id: source, name, url: url + '/news.aspx', lastSuccessAt: now, status: 'ok', count: 1});
    after.events.push({...listing, source, id: source + '-sample', start: day, end: day,
      url: url + '/shownews.aspx?getId=1', image: url + '/upload/news/a.jpg', origin: 'automatic'});
  }
  const mixed = structuredClone(after);
  mixed.generatedAt = '2026-12-22T20:00:00Z';
  mixed.events[1].url = after.events[2].url;
  mixed.events[1].image = after.events[2].image;
  const {page} = await visit(t, {width: 320, onRead: (route, n) => route.fulfill({json: [before, after, mixed][n - 1]})});
  const filter = page.locator('#cinema-filter');
  const day = page.getByLabel('活動日期');
  const refresh = page.getByRole('button', {name: '重新整理'});
  await filter.selectOption('vieshow');
  await day.fill('2026-12-25');
  await page.clock.fastForward(7_300_000);
  await refresh.click();
  await page.locator('option[value="uch"]').waitFor({state: 'attached'});
  assert.equal(await filter.inputValue(), 'vieshow');
  assert.equal(await day.inputValue(), '2026-12-25');
  for (const item of after.events.slice(1)) {
    await filter.selectOption(item.source);
    await day.fill(item.start);
    await openFilm(page);
    await page.getByRole('button', {name: /查看星海/}).click();
    assert.equal(await page.locator('#official').getAttribute('href'), item.url);
    await page.locator('#preview img').evaluate(i => i.decode());
    assert.equal(await page.locator('#preview img').getAttribute('src'), item.image);
    await page.keyboard.press('Escape');
    await closeFilm(page);
    await day.fill(item.start === '2026-12-25' ? '2026-12-26' : '2026-12-25');
    assert.equal(await page.locator('article').count(), 0);
  }
  await filter.selectOption('uch');
  await page.clock.fastForward(7_300_000);
  await refresh.click();
  await page.getByText('暫無海報圖', {exact: true}).waitFor();
  await openFilm(page);
  await page.getByRole('button', {name: /查看星海/}).click();
  assert.equal(await page.locator('#official').getAttribute('href'), null);
  assert.equal(await page.locator('#preview img.poster').count(), 0);
});

test('舊分頁遇到未支援影城時，保留原查詢並提示整頁重載', async t => {
  const first = data([events[1]]);
  const next = {...first, generatedAt: '2026-12-22T18:00:00Z',
    sources: [...first.sources, {...spot, id: 'unknown', count: 0}]};
  const {page} = await visit(t, {onRead: (route, n) => route.fulfill({json: n === 1 ? first : next})});
  await page.getByRole('searchbox').fill('星海');
  await page.clock.fastForward(7_300_000);
  await page.getByRole('button', {name: '重新整理'}).click();
  await page.getByText(/重新整理失敗/).waitFor();
  assert.match(await page.locator('#stale-message').innerText(), /重新載入網頁/);
  assert.equal(await page.getByRole('searchbox').inputValue(), '星海');
  assert.equal(await page.locator('article').count(), 1);
  assert.equal(await page.locator('option[value="unknown"]').count(), 0);
});

test('名稱優先，尺寸移位與張數不重複，單款只顯示一張圖並保留各館原文', async t => {
  const first = {...listing, gift: '1 張 制霸款 A3 海報', imageKind: 'gift'};
  const second = {...events[2], movie: listing.movie, gift: 'Ａ３制霸款海報 1 張'};
  const {page} = await visit(t, {snapshot: data([
    first, second, {...first, id: 'vieshow-a2', gift: '制霸款 A2 海報'},
    {...first, id: 'vieshow-other', gift: '制霸款 IMAX A3 海報'},
  ])});
  await openFilm(page);
  assert.equal(await page.locator('.gift').count(), 3);
  const group = page.getByRole('group', {name: '制霸款 A3 海報', exact: true});
  assert.equal(await group.locator('.poster').count(), 1);
  assert.equal(await group.locator('.offer').count(), 2);
  await group.getByRole('button', {name: /查看星海.*光點/}).click();
  assert.equal(await page.locator('#gift').innerText(), second.gift);
  assert.equal(await page.locator('#official').getAttribute('href'), second.url);
  await page.keyboard.press('Escape');
  await closeFilm(page);
  await page.getByRole('searchbox').fill('制霸款');
  await page.locator('#cinema-filter').selectOption('spot');
  assert.deepEqual(await offerIds(page), [second.id]);
});

test('通稱與款式不同的場次不相併，電影圖只作封面，活動圖不發出請求', async t => {
  const {page, requests} = await visit(t, {snapshot: data([
    {...listing, imageKind: 'announcement', gift: '特典海報', description: '兩場款式不同'},
    {...listing, imageKind: 'announcement', gift: '特典海報', id: 'vieshow-2', description: '兩場款式不同'},
    {...events[2], gift: '特典海報', movie: listing.movie, imageKind: 'movie'},
  ])});
  await openFilm(page);
  assert.equal(await page.locator('.gift').count(), 3);
  assert.match(await page.locator('#film').innerText(), /款名待確認/);
  await page.locator('.offer').first().click();
  assert.equal(await page.locator('.summary .poster[src]').getAttribute('src'), events[2].image);
  assert.equal(await page.locator('.gift .poster, #preview .poster').count(), 0);
  assert.equal(await page.locator('#official').getAttribute('href'), listing.url);
  assert.ok(!requests.includes(listing.image));
});

const montage = 'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic002.jpg';
const nightTrain = {...events[2], id: 'spot-79eebd198af90575', image: montage, movie: '南國再見，南國',
  gift: '侯導題字・夜車版 工藝特典海報', week: 1};

test('同一官網拼圖依款名分開，清單、明細和放大都只看該款', async t => {
  const {page} = await visit(t, {width: 390, snapshot: data([
    nightTrain,
    {...nightTrain, id: 'spot-26ca298da42496fa', gift: '侯導題字・火車版 工藝特典海報', week: 2},
  ])});
  await openFilm(page);
  assert.equal(await page.locator('.gift').count(), 2);
  const train = page.getByRole('group', {name: /火車版/});
  await train.scrollIntoViewIfNeeded();
  await train.locator('.crop img[src]').evaluate(img => img.decode());
  await train.locator('.offer').click();
  await page.locator('#preview .crop img').evaluate(img => img.decode());
  await page.locator('#preview button').click();
  await page.locator('#photo .crop img').evaluate(img => img.decode());
  for (const sel of ['.gift:last-child', '#preview', '#photo']) {
    assert.ok(await page.locator(sel + ' .crop').evaluate(frame => {
      const img = frame.querySelector('img');
      const {width, height, x} = frame.getBoundingClientRect();
      const scale = img.getBoundingClientRect().width / img.naturalWidth;
      return Math.abs(width / height - 310 / 219) < 0.01 &&
        Math.abs((x - img.getBoundingClientRect().x) / scale - 923) < 1;
    }), sel);
  }
});

test('拼圖換網址、尺寸或款名時隱藏整張圖', async t => {
  for (const change of [{image: montage + '?new'}, {gift: '新款海報'}, {}]) {
    const {page} = await visit(t, {snapshot: data([{...nightTrain, ...change}]), wrongSize: true});
    await openFilm(page);
    await page.locator('.offer').click();
    await page.locator('#preview .missing').waitFor();
    assert.equal(await page.locator('#preview .poster').count(), 0);
  }
});

test('套組逐款列出，重複活動只計一次，搜尋只命中該款並可追溯整組條件', async t => {
  const set = {...listing, gift: '1 張 星河海報 A3、1 張 晨光版 A3 海報', imageKind: 'movie'};
  const other = {...events[2], movie: listing.movie, gift: 'A3 星河海報'};
  const {page} = await visit(t, {snapshot: data([set, other])});
  await openFilm(page);
  assert.deepEqual(await page.locator('.gift h3').allInnerTexts(), ['星河海報 A3', '晨光版 A3 海報']);
  assert.match(await page.locator('#count').innerText(), /2 筆活動/);
  assert.equal(await page.locator('.offer').count(), 3);
  await closeFilm(page);
  await page.getByRole('searchbox').fill('晨光版');
  await openFilm(page);
  assert.deepEqual(await filmOfferIds(page), [set.id]);
  assert.match(await page.locator('.offer').innerText(), /星河海報.*晨光版/);
  assert.equal(await page.locator('.gift .poster').count(), 0);
  assert.equal(await page.locator('.summary .poster[src]').getAttribute('src'), set.image);
  await closeFilm(page);
  await page.getByRole('searchbox').fill('星河 威秀');
  await openFilm(page);
  assert.deepEqual(await filmOfferIds(page), [set.id]);
  assert.match(await page.locator('.gift').innerText(), /圖源 光點華山電影館/);
  await page.locator('.offer').click();
  assert.equal(await page.locator('#official').getAttribute('href'), listing.url);
  assert.equal(await page.locator('#gift').innerText(), set.gift);
  assert.equal(await page.locator('#preview .poster').getAttribute('src'), other.image);
});

test('同張活動圖含三款只顯示個別海報，荃妮跨館合併並優先用清晰圖', async t => {
  const item = {...listing, id: 'vieshow-4210', movie: '沙丘：第三部', gift: '厄莉婭、荃妮與命運對峙 A3 海報共 3 張',
    imageKind: 'announcement', image: 'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261221005.JPG'};
  const second = {...events[2], movie: item.movie, gift: '荃妮 A3 海報'};
  const {page, requests} = await visit(t, {snapshot: data([item, second])});
  const cover = page.locator('.summary img.poster[src]');
  await cover.evaluate(img => img.decode());
  assert.match(await cover.getAttribute('src'), /^https:\/\/assets\.showtimes\.com\.tw\/images\//);
  assert.ok(!requests.includes(item.image) && !requests.includes(second.image));
  await openFilm(page);
  assert.equal(await page.locator('.gift').count(), 3);
  assert.equal(await page.locator('.offer').count(), 4);
  assert.equal(await page.locator('.gift .crop').count(), 2);
  await closeFilm(page);
  await page.getByRole('searchbox').fill('荃妮');
  await openFilm(page);
  assert.equal(await page.locator('.gift').count(), 1);
  assert.equal(await page.locator('.gift .poster[src]').getAttribute('src'), second.image);
  assert.match(await page.locator('#count').innerText(), /2 筆活動/);
});

test('同名不同尺寸不經過未標尺寸的公告合併，款名不移除角色或套組', async t => {
  const gifts = ['晨光版 A3 海報', '晨光版海報', '晨光版 A2 海報', '晨光版 A3 海報組 11 張', '晨光版 A3 海報（小狼）'];
  const {page} = await visit(t, {snapshot: data(gifts.map((gift, i) => ({...listing, id: 'vieshow-' + i, gift})))});
  await openFilm(page);
  assert.deepEqual(await page.locator('.gift h3').allTextContents(), gifts);
});

test('每筆核過的電影封面和公告圖都符合影城名單，各款範圍合法', async t => {
  const {page} = await visit(t);
  const invalid = await page.evaluate(() => {
    const errors = [];
    const films = new Set();
    // biome-ignore lint/correctness/noUndeclaredVariables: 讀取網站的電影圖核對表
    for (const [name, source, url] of filmPosters) {
      // biome-ignore lint/correctness/noUndeclaredVariables: 使用網站的片名比對規則
      const key = groupKey(name);
      // biome-ignore lint/correctness/noUndeclaredVariables: 使用網站的影城圖片名單
      if (!key || films.has(key) || !official(url, source, true)) errors.push(name);
      films.add(key);
    }
    // biome-ignore lint/correctness/noUndeclaredVariables: 隔離頁面載入網站程式後讀取核對表
    for (const [id, [movie, gift, names, image, width, height, ...boxes]] of reviewed) {
      if (!movie || !gift || names?.some(n => !n.trim())) errors.push(id);
      if (!image) continue;
      // biome-ignore lint/correctness/noUndeclaredVariables: 以頁面相同的網址檢查驗證核對表
      if (!official(encodeURI(image), id.split('-')[0], true) || boxes.length !== (names?.length || 1) ||
          boxes.some(([x, y, w, h]) => !(x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= width && y + h <= height))) errors.push(id);
    }
    return errors;
  });
  assert.deepEqual(invalid, []);
});

test('不同張數的單款仍在一起，領取張數及套組不會被抹掉', async t => {
  const {page} = await visit(t, {snapshot: data([
    {...listing, gift: '星光款 A3 海報'},
    {...events[2], movie: listing.movie, gift: '３ 張 A3 星光款海報'},
    {...listing, id: 'vieshow-set', gift: '星光款 A3 海報組 2 張'},
  ])});
  await openFilm(page);
  assert.equal(await page.locator('.gift').count(), 2);
  const stars = page.getByRole('group', {name: '星光款 A3 海報', exact: true});
  assert.equal(await stars.locator('.offer').count(), 2);
  assert.match(await stars.innerText(), /３ 張 A3 星光款海報/);
  assert.match(await page.locator('.gift').last().innerText(), /星光款 A3 海報組 2 張/);
});

const cors = {'access-control-allow-origin': '*', 'access-control-allow-headers': 'content-type'};
async function openReports(page) {
  await openFilm(page, '星海');
  await page.locator('#film [data-event-id="vieshow-a"]').click();
  await page.locator('#detail').waitFor();
}

test('網友回報標明來源與筆數，送出後重新讀取', async t => {
  const sent = [];
  const rows = [
    {venue: '台北甲館', poster: 0, soldOut: true, reports: 1, latest: '2026-12-22T06:20:00.123+00:00'},
    {venue: '台北甲館', poster: 0, soldOut: false, reports: 3, latest: '2026-12-22T05:00:00+00:00'},
    {venue: '台北甲館', poster: 1, soldOut: true, reports: 9, latest: '2026-12-22T06:00:00+00:00'},
    {venue: '別家', poster: 0, soldOut: true, reports: 9, latest: '2026-12-22T06:00:00+00:00'},
  ];
  const {page, requests} = await visit(t, {reports: (route, request) => {
    if (request.method() === 'OPTIONS') return route.fulfill({status: 204, headers: cors});
    if (request.method() === 'POST') {
      sent.push(request.postDataJSON());
      rows[0].reports = 2;
      return route.fulfill({status: 201, headers: cors, json: {saved: true}});
    }
    return route.fulfill({headers: cors, json: {reports: rows}});
  }});
  await openReports(page);
  const list = page.locator('#report-list');
  await list.getByText('有人回報已發完，尚待更多確認，12/22 14:20').waitFor();
  await list.getByText('3 筆回報還有，最近 12/22 13:00').waitFor();
  assert.equal(await list.locator('li').count(), 1);
  assert.match(await page.locator('#reports-title').textContent(), /非影城公告/);
  assert.ok(!requests.some(url => url.includes('challenges.cloudflare.com')));
  await page.getByRole('button', {name: '已發完', exact: true}).click();
  await list.getByText('2 筆回報已發完').waitFor();
  assert.equal(await page.locator('#report-status').textContent(), '已收到回報，謝謝');
  assert.deepEqual(sent, [{event: 'vieshow-a', venue: '台北甲館', poster: 0, soldOut: true, token: 'token-report'}]);
});

test('多間分店須先選擇，回報服務故障不影響活動內容', async t => {
  let blocked = true;
  const snapshot = data([{...listing, venues: ['台北甲館', '乙館', '全台威秀影城']}]);
  const {page} = await visit(t, {snapshot, noTurnstile: () => blocked, reports: route => route.abort()});
  await openReports(page);
  await page.getByText('暫時無法讀取網友回報').waitFor();
  assert.equal(await page.locator('#movie').textContent(), '星海');
  assert.deepEqual(await page.locator('#report-venue option').allTextContents(), ['選擇分店', '台北甲館', '乙館']);
  const button = page.getByRole('button', {name: '還有', exact: true});
  await button.click();
  await page.getByText('請先選擇分店').waitFor();
  await page.locator('#report-venue').selectOption('乙館');
  await button.click();
  await page.getByText('無法確認不是機器人，請稍後再試').waitFor();
  blocked = false;
  await button.click();
  await page.getByText('回報沒有送出，請稍後再試').waitFor();
  assert.ok(await button.isEnabled());
});

test('未開始、已結束或分店不明的活動不開放回報', async t => {
  const snapshot = data([
    {...listing, id: 'vieshow-1', venues: []}, {...listing, id: 'vieshow-2', venues: ['全台威秀影城']},
    {...listing, id: 'vieshow-3', start: '2026-12-24', end: '2026-12-25'},
  ]);
  const {page, requests} = await visit(t, {snapshot, reports: route => route.abort()});
  for (const [id, period] of [['vieshow-1'], ['vieshow-2'], ['vieshow-3', '即將開始']]) {
    if (period) await page.getByRole('button', {name: period}).click();
    await openFilm(page, '星海');
    await page.locator(`#film [data-event-id="${id}"]`).click();
    assert.ok(await page.locator('#reports').isHidden(), id);
    await page.keyboard.press('Escape');
    await closeFilm(page);
  }
  assert.ok(!requests.some(url => url.includes('supabase')));
});

test('驗證逾時、不支援或載入過久時可再按一次', async t => {
  for (const outcome of ['timeout-callback', 'unsupported-callback', 'error-callback']) {
    const {page} = await visit(t, {outcome: () => outcome, reports: route => route.abort()});
    await openReports(page);
    const button = page.getByRole('button', {name: '還有', exact: true});
    await button.click();
    await page.getByText('無法確認不是機器人，請稍後再試').waitFor();
    assert.ok(await button.isEnabled(), outcome);
  }
  const {page} = await visit(t, {noTurnstile: () => new Promise(() => {}), reports: route => route.abort()});
  await openReports(page);
  await page.getByRole('button', {name: '還有', exact: true}).click();
  await page.getByText('正在確認不是機器人').waitFor();
  await page.clock.runFor(20000);
  await page.getByText('無法確認不是機器人，請稍後再試').waitFor();
});

test('關閉後重開同一活動，前一次未完成的回報不會送出', async t => {
  let release;
  const held = new Promise(resolve => { release = resolve; });
  const sent = [];
  const {page} = await visit(t, {noTurnstile: () => held, reports: (route, request) => {
    if (request.method() === 'POST') sent.push(request.postDataJSON().soldOut);
    return route.fulfill({status: request.method() === 'OPTIONS' ? 204 : 200, headers: cors,
      ...(request.method() !== 'OPTIONS' && {json: {reports: []}})});
  }});
  await openReports(page);
  await page.getByRole('button', {name: '已發完', exact: true}).click();
  await page.keyboard.press('Escape');
  await page.locator('#film [data-event-id="vieshow-a"]').click();
  await page.getByRole('button', {name: '還有', exact: true}).click();
  release(false);
  await page.getByText('已收到回報，謝謝').waitFor();
  assert.deepEqual(sent, [false]);
  assert.equal(await page.evaluate(() => window.widgets), 1);
});
