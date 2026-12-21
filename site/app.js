// biome-ignore lint/suspicious/noRedundantUseStrict: 首頁以傳統 script 載入，需明確開啟嚴格模式
'use strict';

const $ = selector => document.querySelector(selector);

function setupTheme() {
  const button = $('#theme');
  const system = matchMedia('(prefers-color-scheme: dark)');
  const key = 'cinema-posters-theme';
  let preference;
  try {
    const saved = localStorage.getItem(key);
    if (saved === 'dark' || saved === 'light') preference = saved;
  } catch {
    // 瀏覽器禁止儲存時，仍可在本頁切換
  }
  function apply() {
    const dark = preference ? preference === 'dark' : system.matches;
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    button.title = dark ? '切換至淺色模式' : '切換至深色模式';
    button.setAttribute('aria-label', button.title);
    button.querySelector('use').setAttribute('href', dark ? '#sun' : '#moon');
  }
  button.onclick = () => {
    const dark = document.documentElement.dataset.theme !== 'dark';
    // 切回系統目前的配色時，恢復自動跟隨
    preference = dark === system.matches ? null : dark ? 'dark' : 'light';
    apply();
    try {
      if (preference) localStorage.setItem(key, preference);
      else localStorage.removeItem(key);
    } catch {
      // 保留本頁選擇
    }
  };
  system.addEventListener('change', apply);
  apply();
  button.hidden = false;
}

setupTheme();

const hosts = {
  broadway: ['www.broadway-cineplex.com.tw'],
  vieshow: ['www.vscinemas.com.tw', 'www.unicornpopcorn.com.tw'],
  showtimes: ['www.showtimes.com.tw', 'assets.showtimes.com.tw'],
  ambassador: ['www.ambassador.com.tw'],
  sk: ['www.skcinemas.com', 'skcit.skcinemas.com'],
  miramar: ['www.miramarcinemas.tw'],
  miranew: ['www.miranewcinemas.com'],
  in89: ['www.in89cinemax.com', 'img.in89cinemax.com'],
  venice: ['www.venice-cinemas.com.tw'],
  spot: ['www.spot-hs.org.tw'],
  mld: ['mldcinema.com.tw'],
  taipei: ['www.spot.org.tw'],
  uch: ['www.uch-movies.tw'],
  chiayi: ['www.3d-movies.tw'],
};
const preferred = ['vieshow', 'showtimes'];
const kinds = {gift: '特典示意圖', announcement: '活動宣傳圖', movie: '電影主視覺'};
const clock = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Taipei', dateStyle: 'short', timeStyle: 'short', hourCycle: 'h23',
});
const taipei = time => clock.format(new Date(time)).replaceAll('-', '/');
const localDay = () => taipei(Date.now()).slice(0, 10).replaceAll('/', '-');
const delayed = time => !time || Date.now() - Date.parse(time) > 2 * 60 * 60 * 1000;
const fold = value => value.normalize('NFKC').toLowerCase().replaceAll('臺', '台');

const query = $('#query');
const cinema = $('#cinema-filter');
const date = $('#date-filter');
const detail = $('#detail');
const refresh = $('#refresh');
const staleMessage = $('#stale-message');
const warning = staleMessage.textContent;
const prompt = $('#prompt');
const sources = new Map();
let snapshot;
let today = localDay();
let period = 'recent';

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function icon(id) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS(svg.namespaceURI, 'use');
  use.setAttribute('href', '#' + id);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

function validText(value, max) {
  return typeof value === 'string' && value.trim() && [...value].length <= max &&
    // biome-ignore lint/suspicious/noControlCharactersInRegex: 刻意比對並拒絕外來文字中的控制字元
    !/[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]/u.test(value);
}

// 第 1 個主機才可作為公告連結，其他主機僅供該影城圖片使用
function official(value, source, image = false) {
  if (!validText(value, 2048) || !Object.hasOwn(hosts, source)) return false;
  try {
    const url = new URL(value);
    const [website, cdn] = hosts[source];
    const decoded = decodeURIComponent(value);
    return value.startsWith('https://' + url.hostname + '/') &&
      (url.hostname === website || (image && url.hostname === cdn)) &&
      !/\s/u.test(value) && !decoded.includes('\\') &&
      validText(decoded, 2048);
  } catch {
    return false;
  }
}

function validDay(day) {
  return typeof day === 'string' && /^\d{4}-\d\d-\d\d$/.test(day) &&
    Number.isFinite(Date.parse(day)) && new Date(day).toISOString().startsWith(day);
}

function validTime(time) {
  return typeof time === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(time) &&
    Number.isFinite(Date.parse(time)) && new Date(time).toISOString() === time.replace('Z', '.000Z');
}

function validate(data) {
  if (data.version !== 1 || !validTime(data.generatedAt) ||
      !Array.isArray(data.sources) || !data.sources.length || data.sources.length > Object.keys(hosts).length ||
      !Array.isArray(data.events) || data.events.length > 700) throw new Error('資料格式錯誤');
  const seen = new Set();
  for (const source of data.sources) {
    if (!Object.hasOwn(hosts, source.id) || seen.has(source.id) || !validText(source.name, 60) ||
        !['ok', 'partial', 'error'].includes(source.status) ||
        !(source.lastSuccessAt === null && source.status !== 'ok' || validTime(source.lastSuccessAt)) ||
        !Number.isInteger(source.count) || source.count < 0 || source.count > 256) throw new Error('影城資料錯誤');
    seen.add(source.id);
  }
  const ids = new Set();
  for (const e of data.events) {
    if (!seen.has(e.source) || !validText(e.id, 160) || ids.has(e.id) ||
        !validText(e.movie, 240) || !validText(e.gift, 240) || !validText(e.description, 1200) ||
        !(e.sessions === null || validText(e.sessions, 500)) ||
        !(e.week === null || Number.isSafeInteger(e.week) && e.week > 0) ||
        !Array.isArray(e.venues) || e.venues.length > 64 || !e.venues.every(v => validText(v, 120)) ||
        ![e.start, e.end].every(day => day === null || validDay(day)) || (e.start && e.end && e.start > e.end) ||
        !Array.isArray(e.dates) || e.dates.length > 366 ||
        !e.dates.every((d, i) => validDay(d) && (!i || d > e.dates[i - 1]) &&
          (!e.start || d >= e.start) && (!e.end || d <= e.end)) ||
        !validTime(e.checkedAt) || !['automatic', 'verified'].includes(e.origin)) throw new Error('活動資料錯誤');
    ids.add(e.id);
  }
  return data;
}

function dayLabel(day, full = false) {
  const label = day.replaceAll('-', '/');
  return full || day.slice(0, 4) !== today.slice(0, 4) ? label : label.slice(5);
}

function datesLabel(e, full = false) {
  if (e.dates.length) {
    return e.dates.map(d => dayLabel(d, full)).join('、');
  }
  if (!e.start && !e.end) return '活動日期待確認';
  if (!e.start) return dayLabel(e.end, full) + ' 截止，開始日待確認';
  if (!e.end) return dayLabel(e.start, full) + ' 起，截止日待確認';
  if (e.start === e.end) return dayLabel(e.start, full);
  return dayLabel(e.start, full) + ' – ' + dayLabel(e.end, full);
}

function includesDay(e, day) {
  return e.dates.length ? e.dates.includes(day) : e.start && e.end && e.start <= day && day <= e.end;
}

function phase(e) {
  const last = e.dates.at(-1) || e.end;
  const first = e.dates[0] || e.start;
  if (last && last < today) return 'ended';
  if (first && first > today) return 'coming';
  return 'recent';
}

// 完整的週次詞只比對官網明載的週次，不從贈品文字或日期推算
function searchWords(value) {
  const text = fold(value)
    .replace(/第\s*(\d+|[一二三四五六七八九十]+)\s*[週周](?=\s|$)/g, ' 第$1週')
    .replace(/首[週周](?=\s|$)/g, ' 第1週');
  return text.trim().split(/\s+/).map(word => {
    const numeric = word.match(/^第(\d+)週$/);
    if (numeric) return Number(numeric[1]);
    const chinese = word.match(/^第(?:([一二三四五六七八九]?)十)?([一二三四五六七八九]?)週$/);
    if (!chinese) return word;
    const digits = '〇一二三四五六七八九';
    const tens = chinese[1] === undefined ? 0 : digits.indexOf(chinese[1] || '一');
    return tens * 10 + digits.indexOf(chinese[2] || '〇');
  });
}

function matchesWeek(e, week) {
  if (e.week !== null) return e.week === week;
  // 百老匯的多週方案在場次開頭標示週次區間
  const range = e.sessions?.match(/^第 ([1-9]\d?) 至 ([1-9]\d?) 週(?:$|，(?:限|指定))/);
  if (!range) return false;
  const start = Number(range[1]), end = Number(range[2]);
  return start < end && start <= week && week <= end;
}

function matches(e, words) {
  if (cinema.value && e.source !== cinema.value) return false;
  if (date.value) {
    if (!includesDay(e, date.value)) return false;
  } else if (period === 'recent' ? phase(e) === 'ended' : phase(e) !== period) {
    return false;
  }
  const movie = e.movie.replace(/\s+/g, '');
  const haystack = fold([movie, sources.get(e.source).name, e.gift, e.sessions, ...e.venues].join(' '));
  return words.every(word => typeof word === 'number' ? matchesWeek(e, word) : haystack.includes(word));
}

function sortDate(e) {
  if (phase(e) === 'ended') return e.dates.at(-1) || e.end;
  return e.dates.find(d => d >= today) || (e.start > today ? e.start : e.end) || '9999-12-31';
}

function order(a, b) {
  if (period === 'ended') return sortDate(b).localeCompare(sortDate(a));
  return sortDate(a).localeCompare(sortDate(b)) || Number(!a.image) - Number(!b.image) ||
    Number(a.imageKind === 'movie') - Number(b.imageKind === 'movie') || (a.week || 0) - (b.week || 0);
}

const groupKey = text => fold(text).replace(/\s+/g, '');
const title = e => groupKey(e.movie);

function groupBy(entries, key) {
  const groups = new Map();
  for (const e of entries) {
    const name = key(e);
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(e);
  }
  return [...groups.values()];
}

// 只有未篩選的近期首頁優先展示威秀、秀泰有圖有日期的電影
function sortedEvents(words, filtered) {
  const entries = snapshot.events.filter(e => matches(e, words)).sort(order);
  if (filtered) return entries;
  const candidates = entries.filter(e => (e.dates.length || (e.start && e.end)) && hasPhoto(e));
  let [vieshow, showtimes] = preferred.map(id => candidates.find(e => e.source === id));
  if (vieshow && showtimes && title(vieshow) === title(showtimes)) {
    const other = candidates.filter(e => title(e) !== title(vieshow));
    const next = other.find(e => e.source === 'showtimes');
    if (next) showtimes = next;
    else vieshow = other.find(e => e.source === 'vieshow') || vieshow;
  }
  const first = [vieshow, showtimes].filter(Boolean);
  for (const e of candidates) {
    if (first.length === 4) break;
    if (!first.some(item => title(item) === title(e))) first.push(e);
  }
  return [...first, ...entries.filter(e => !first.includes(e))];
}

function sourceState(s) {
  if (s.status === 'error') return '更新失敗';
  if (s.status === 'partial') return '部分更新';
  if (delayed(s.lastSuccessAt)) return '更新延遲';
  return '已更新';
}

function openDialog(dialog) {
  dialog.showModal();
  dialog.querySelector('.dialog-content').scrollTo(0, 0);
}

function showSources() {
  const list = $('#source-list');
  list.replaceChildren();
  $('#snapshot').textContent = '網站更新於 ' + taipei(snapshot.generatedAt) + '（台灣時間）';
  for (const s of sources.values()) {
    const item = element('li');
    const label = element('span', s.name);
    if (official(s.url, s.id)) {
      const link = element('a', s.name);
      link.href = s.url;
      link.rel = 'noopener noreferrer';
      link.target = '_blank';
      link.append(icon('external'));
      label.replaceChildren(link);
    }
    const status = sourceState(s);
    const record = element('span', status + '，收錄 ' + s.count + ' 筆', status === '已更新' ? '' : 'warning');
    const last = s.lastSuccessAt ? '上次完整更新 ' + taipei(s.lastSuccessAt) : '尚無完整更新紀錄';
    const manual = snapshot.events.filter(e => e.source === s.id && e.origin === 'verified').length;
    const note = (manual ? '，其中 ' + manual + ' 筆人工核對' : '') + (s.id === 'taipei' ? '，排程僅比對圖文清單' : '');
    item.append(label, record, element('small', last + note));
    list.append(item);
  }
  openDialog($('#sources'));
}

function refreshTime() {
  const stale = delayed(snapshot.generatedAt);
  $('#stale').hidden = !stale;
  $('#updated').textContent = taipei(snapshot.generatedAt).slice(5) + ' 更新';
  const count = snapshot.sources.filter(s => sourceState(s) !== '已更新').length;
  $('#sources-label').textContent = count ? count + ' 家影城待更新' : '資料來源';
  $('#status').classList.toggle('delayed', !!count);
  if (today !== localDay() && !$('dialog[open]')) {
    today = localDay();
    render();
  }
}

// 官網有些圖片是多片拼版，只在清單放大核過的區域，明細保留全圖
function posterRegion(e, img) {
  if (e.source !== 'spot' || img.naturalWidth !== 1240) return;
  const page = e.image.match(/\/anniversary\/anniversary2026\/pic00([2567])\.jpg$/);
  if (!page) return;
  const regions = {
    2: [
      ['海上花', 8, 8, 242, 337], ['千禧曼波', 268, 126, 310, 219],
      ['夜車版', 595, 126, 310, 219], ['火車版', 923, 126, 310, 219],
    ],
    5: [
      ['遮蔽的天空', 14, 17, 274, 396], ['俘虜', 327, 17, 275, 396],
      ['裸體午餐', 641, 17, 274, 396], ['末代皇帝', 963, 27, 255, 381],
    ],
    6: [
      ['燕尾蝶', 17, 17, 225, 325], ['就是柳柳的他', 508, 17, 225, 325],
      ['無用之人', 999, 17, 225, 325],
    ],
    7: [['深夜的戀人們', 385, 15, 222, 323], ['東京教父', 631, 15, 224, 323]],
  };
  return regions[page[1]].find(([name]) => e.movie.includes(name) || e.gift.includes(name));
}

function montage(e, img) {
  const region = posterRegion(e, img);
  if (!region) return;
  const [, x, y, w, h] = region;
  const frame = element('span', '', 'crop');
  frame.style.aspectRatio = w + '/' + h;
  frame.classList.toggle('landscape', w > h);
  img.style.width = 100 * img.naturalWidth / w + '%';
  img.style.left = -100 * x / w + '%';
  img.style.top = -100 * y / h + '%';
  img.replaceWith(frame);
  frame.append(img);
}

const near = new IntersectionObserver(entries => {
  for (const {isIntersecting, target} of entries) {
    if (!isIntersecting) continue;
    near.unobserve(target);
    target.src = target.dataset.src;
  }
});

function fallback(box, message) {
  const mark = element('img');
  mark.src = './ticket.svg';
  mark.alt = '';
  box.classList.add('missing');
  box.replaceChildren(mark, element('span', message));
}

function hasPhoto(e) {
  return Object.hasOwn(kinds, e.imageKind) && official(e.image, e.source, true);
}

function photo(e, mode) {
  const box = element(mode === 'card' ? 'span' : 'div', '', 'art');
  if (!hasPhoto(e)) {
    fallback(box, '暫無圖片');
    return box;
  }
  const kind = kinds[e.imageKind];
  const img = element('img', '', 'poster');
  img.alt = mode === 'card' ? '' : e.movie + ' ' + kind;
  img.decoding = 'async';
  img.referrerPolicy = 'no-referrer';
  img.onerror = () => fallback(box, '圖片暫時無法載入');
  if (mode === 'card') {
    img.loading = 'lazy';
    img.dataset.src = e.image;
    img.onload = () => montage(e, img);
    box.append(img);
    near.observe(img);
  } else if (mode === 'detail') {
    const open = element('button');
    open.setAttribute('aria-label', '放大' + kind);
    open.setAttribute('aria-haspopup', 'dialog');
    open.append(img, icon('zoom'));
    open.onclick = () => {
      $('#photo-caption').textContent = img.alt;
      $('#photo .dialog-content').replaceChildren(photo(e, 'full'));
      openDialog($('#photo'));
    };
    box.append(open);
    img.src = e.image;
  } else {
    img.onload = () => {
      const section = box.parentElement;
      if (!section) return;
      const region = posterRegion(e, img);
      const center = region ? region[1] + region[3] / 2 : img.naturalWidth / 2;
      section.scrollLeft = center - section.clientWidth / 2;
    };
    box.append(img);
    img.src = e.image;
  }
  return box;
}

function showDetail(e) {
  const source = sources.get(e.source);
  $('#theater').textContent = source.name + (e.week ? '　第 ' + e.week + ' 週' : '');
  $('#movie').textContent = e.movie;
  $('#gift').textContent = e.gift;
  const picture = photo(e, 'detail');
  $('#preview').replaceChildren(picture);
  if (Object.hasOwn(kinds, e.imageKind)) {
    $('#preview').append(element('p', kinds[e.imageKind]));
  }
  const conditions = $('#conditions');
  conditions.replaceChildren();
  for (const [label, value] of [
    [e.dates.length ? '指定日期' : '活動日期', datesLabel(e, true)],
    ['適用場次', e.sessions || '請查閱影城公告'],
    ...(e.venues.length ? [['適用分店', e.venues.join('、')]] : []),
    ['領取方式', e.description],
  ]) conditions.append(element('dt', label), element('dd', value));
  const state = sourceState(source);
  $('#note').textContent = (state === '已更新' ? '' : '此影城' + state + '，') +
    '特典可能提前送完，購票前請向影城確認';
  $('#checked').textContent = (e.origin === 'verified' ? '人工核對 ' : '自動核對 ') + taipei(e.checkedAt);
  const link = $('#official');
  link.hidden = !official(e.url, e.source);
  if (link.hidden) link.removeAttribute('href');
  else link.href = e.url;
  openDialog(detail);
}

function thumbnail(e) {
  const thumb = element('span', '', 'thumb');
  thumb.append(photo(e, 'card'));
  if (hasPhoto(e)) thumb.append(element('small', kinds[e.imageKind]));
  return thumb;
}

function fact(label, value, className) {
  const field = element('span', '', className);
  field.append(element('small', label), element('span', value));
  return field;
}

function offer(e) {
  const name = sources.get(e.source).name;
  const open = element('button', '', 'offer');
  open.setAttribute('aria-haspopup', 'dialog');
  open.append(element('span', '查看' + e.movie + '，' + e.gift + '，', 'accessible'));
  open.dataset.eventId = e.id;
  open.onclick = () => showDetail(e);
  const meta = element('span', name, 'meta');
  if (e.week) meta.append(element('strong', '第 ' + e.week + ' 週'));
  const venues = e.venues.join('、');
  if (venues && venues !== name) {
    meta.append(element('small', e.venues.length > 4 ? '查看 ' + e.venues.length + ' 間分店' : venues));
  }
  open.append(thumbnail(e), meta, fact('適用場次', e.sessions || '場次待確認', 'session'),
    fact('適用日期', datesLabel(e), 'calendar'), fact('領取方式', e.description, 'redemption'), icon('arrow'));
  return open;
}

function posterGroup(entries, id) {
  const group = element('div', '', 'gift');
  const heading = element('h3', entries[0].gift);
  heading.id = id;
  group.setAttribute('role', 'group');
  group.setAttribute('aria-labelledby', id);
  group.append(heading, ...entries.map(offer));
  return group;
}

function movieRow(entries, index, expanded) {
  const row = element('article');
  const summary = element('div', '', 'summary');
  const heading = element('h2');
  const toggle = element('button', entries[0].movie);
  const offers = element('div', '', 'offers');
  offers.id = 'offers-' + index;
  const gifts = groupBy([...entries].sort(order), e => groupKey(e.gift));
  toggle.dataset.movie = title(entries[0]);
  toggle.setAttribute('aria-controls', offers.id);
  function setExpanded(show) {
    if (show && !offers.childElementCount) {
      if (gifts.length < entries.length) {
        offers.append(element('p', '同名海報集中列出，圖樣請以各場次公告為準'));
      }
      offers.append(...gifts.map((group, i) => posterGroup(group, offers.id + '-' + i)));
    }
    offers.hidden = !show;
    toggle.setAttribute('aria-expanded', String(show));
  }
  setExpanded(expanded.has(toggle.dataset.movie));
  toggle.onclick = () => setExpanded(offers.hidden);
  heading.append(toggle);
  const info = element('div', '', 'movie-info');
  const brands = [...new Set(entries.map(e => sources.get(e.source).name))];
  const cinemas = element('p');
  cinemas.id = 'cinemas-' + index;
  cinemas.append(icon('cinema'), element('span', brands.join('、')));
  info.append(heading, cinemas);
  const badge = element('span', gifts.length + ' 項海報', 'expand');
  badge.id = 'total-' + index;
  badge.append(icon('arrow'));
  toggle.setAttribute('aria-describedby', cinemas.id + ' ' + badge.id);
  summary.append(thumbnail(entries.find(hasPhoto) || entries[0]), info, badge);
  row.append(summary, offers);
  return row;
}

function reset() {
  query.value = cinema.value = date.value = '';
  period = 'recent';
  render();
  query.focus();
}

function message(title, text, action, onClick) {
  prompt.hidden = false;
  $('#prompt h2').textContent = title;
  $('#prompt p').textContent = text;
  $('#prompt button').textContent = action;
  $('#prompt button').onclick = onClick;
}

function render() {
  const words = searchWords(query.value);
  const filtered = !!(query.value || cinema.value || date.value || period !== 'recent');
  const entries = sortedEvents(words, filtered);
  const movies = groupBy(entries, title);
  $('#reset').hidden = !filtered;
  $('#count').textContent = '共 ' + movies.length + ' 部電影 · ' + entries.length + ' 筆活動';
  $('#date-text').textContent = date.value ? dayLabel(date.value, true) : '選擇日期';
  for (const button of $('#periods').children) {
    button.setAttribute('aria-pressed', String(!date.value && button.dataset.period === period));
  }
  const focused = document.activeElement?.dataset;
  near.disconnect();
  const results = $('#events');
  const expanded = new Set([...results.querySelectorAll('[aria-expanded="true"]')].map(b => b.dataset.movie));
  results.replaceChildren(...movies.map((group, index) => movieRow(group, index, expanded)));
  if (focused?.eventId || focused?.movie) {
    const key = focused.eventId ? 'eventId' : 'movie';
    const target = [...results.querySelectorAll('button')].find(b => b.dataset[key] === focused[key]);
    (target || $('#count')).focus();
  }
  prompt.hidden = true;
  if (entries.length) return;
  if (filtered) {
    const source = sources.get(cinema.value);
    const hint = source && sourceState(source) !== '已更新' ? '此影城' + sourceState(source) + '，可點頁首更新狀態查看原公告' :
      date.value ? '指定日期只列出官網已明載的適用日期' : '試試其他片名，或放寬影城與日期條件';
    message('找不到符合的活動', hint, '清除所有條件', reset);
  } else {
    message('目前沒有近期活動', '可直接查看各影城的官方公告', '查看資料來源', showSources);
  }
}

async function load() {
  const first = !snapshot;
  if (first) {
    $('#updated').textContent = '正在更新';
    prompt.hidden = true;
    $('#loading').hidden = false;
  } else {
    if (refresh.ariaDisabled === 'true') return;
    refresh.ariaDisabled = 'true';
    staleMessage.textContent = '正在重新整理海報資訊…';
  }
  try {
    const response = await fetch('./data.json', {
      signal: AbortSignal.timeout(15000), credentials: 'omit', redirect: 'error',
      cache: first ? 'default' : 'no-cache',
    });
    if (!response.ok) throw new Error('讀取失敗');
    const body = await response.text();
    if (body.length > 900 * 1024) throw new Error('資料過大');
    const next = validate(JSON.parse(body));
    if (!first && next.generatedAt <= snapshot.generatedAt) {
      staleMessage.textContent = '尚無較新資料，購票前請先向影城確認';
      return;
    }
    snapshot = next;
    const selected = cinema.value;
    sources.clear();
    cinema.replaceChildren(new Option('全部影城', ''));
    for (const s of snapshot.sources) sources.set(s.id, s);
    for (const id of new Set([...preferred, ...sources.keys()])) {
      const s = sources.get(id);
      if (s) cinema.append(new Option(s.name, s.id));
    }
    if (sources.has(selected)) cinema.value = selected;
    if (first) {
      $('#filters').disabled = $('#status').disabled = false;
      for (const button of $('#periods').children) button.disabled = false;
      setInterval(refreshTime, 60_000);
      document.addEventListener('visibilitychange', refreshTime);
    }
    const fromRefresh = document.activeElement === refresh;
    staleMessage.textContent = warning;
    refreshTime();
    render();
    if (fromRefresh && $('#stale').hidden) $('#count').focus();
  } catch {
    if (first) {
      $('#updated').textContent = '暫無資料';
      message('暫時讀不到海報資訊', '請確認網路連線，或稍後再試', '重新載入', load);
    } else {
      staleMessage.textContent = '重新整理失敗，仍可查詢上次的資料。若持續失敗，請重新載入網頁';
    }
  } finally {
    refresh.ariaDisabled = 'false';
    $('#loading').hidden = true;
  }
}

query.oninput = cinema.onchange = render;
date.onchange = () => {
  period = 'recent';
  render();
};
for (const button of $('#periods').children) {
  button.onclick = () => {
    period = button.dataset.period;
    date.value = '';
    render();
  };
}
refresh.onclick = load;
$('#reset').onclick = reset;
$('#status').onclick = showSources;
for (const dialog of document.querySelectorAll('dialog')) {
  dialog.querySelector('.close').onclick = () => dialog.close();
  dialog.onclose = refreshTime;
}
load();
