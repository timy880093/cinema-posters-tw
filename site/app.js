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
  mld: ['mldcinema.com.tw', 'shoplineimg.com', 'shop.mld.com.tw'],
  taipei: ['www.spot.org.tw'],
  uch: ['www.uch-movies.tw'],
  chiayi: ['www.3d-movies.tw'],
};
const preferred = ['vieshow', 'showtimes'];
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
const filmDialog = $('#film');
const offers = $('#film .offers');
const detail = $('#detail');
const refresh = $('#refresh');
const staleMessage = $('#stale-message');
const warning = staleMessage.textContent;
const prompt = $('#prompt');
const results = $('#events');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
const sources = new Map();
let snapshot;
let posters;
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
    const [website, cdn, shop] = hosts[source];
    const decoded = decodeURIComponent(value);
    return value.startsWith('https://' + url.hostname + '/') &&
      ([website, shop].includes(url.hostname) || (image && url.hostname === cdn)) &&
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
        !['ok', 'partial', 'error', 'stopped'].includes(source.status) ||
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
  const haystack = fold([movie, title(e), sources.get(e.source).name, e.multiple ? '' : e.gift,
    e.name, groupKey(e.name), e.sessions, ...e.venues].join(' '));
  return words.every(word => typeof word === 'number' ? matchesWeek(e, word) : haystack.includes(word));
}

function sortDate(e) {
  if (phase(e) === 'ended') return e.dates.at(-1) || e.end;
  return e.dates.find(d => d >= today) || (e.start > today ? e.start : e.end) || '9999-12-31';
}

function order(a, b) {
  if (period === 'ended') return sortDate(b).localeCompare(sortDate(a));
  return sortDate(a).localeCompare(sortDate(b)) || Number(!a.art) - Number(!b.art) || (a.week || 0) - (b.week || 0);
}

const groupKey = text => fold(text).replace(/\s+/g, '');
// 僅對照核過的片名異寫，保留其他續集、修復版與黑白版
function film(e) {
  if (e.movie === '沙丘3' && e.gift === '命運對峙 海報') return '沙丘：第三部';
  if (e.movie === '庫洛魔法使 被封印的卡片') return '庫洛魔法使 劇場版：被封印的卡片';
  if (e.movie === '哥吉拉-0.0' && e.sessions?.startsWith('黑白版')) return '哥吉拉-0.0 黑白版';
  return e.movie;
}

const title = e => groupKey(film(e));

// 以完整片單選封面，篩選影城或贈品款式時不換圖
function movieCovers(events) {
  const covers = new Map();
  for (const [name, source, url] of filmPosters) {
    if (official(url, source, true)) covers.set(groupKey(name), {source, url});
  }
  for (const e of events) {
    const key = title(e);
    if (covers.has(key) || e.imageKind !== 'movie' || !official(e.image, e.source, true)) continue;
    // 秀泰特別場的片介可能使用活動版宣傳圖
    if (e.source === 'showtimes' && /^[^，\s]+場(?:，|$)/.test(e.sessions)) continue;
    if (e.source === 'spot' && e.image.includes('/anniversary/')) {
      const rect = anniversaryCovers.get(e.movie);
      if (rect && e.image === 'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic005.jpg') {
        covers.set(key, {source: e.source, url: e.image, width: 1240, height: 436, rect});
      }
    } else {
      covers.set(key, {source: e.source, url: e.image});
    }
  }
  return covers;
}

function posterNames(e) {
  const pair = e.description.match(/含([^、，,]{1,16})、([^、，,]{1,16})兩款特典各乙張/);
  if (e.source === 'spot' && pair && e.gift === 'A3海報1組2張') return [pair[1] + ' A3 海報', pair[2] + ' A3 海報'];
  const items = e.gift.split('、');
  // 僅拆明列的海報清單，保留人名中的頓號和未拆解的套組
  if (items.length > 1 && items.length <= 8 && items.every(s => /海報(?:\s*[AB]\d)?$/.test(s))) {
    return items.map(s => s.trim());
  }
  return [e.gift];
}

function designs(e) {
  const record = reviewed.get(e.id);
  const safe = official(e.image, e.source, true);
  const matchesRecord = record && record[0] === e.movie && record[1] === e.gift &&
    (!record[3] || (safe && decodeURIComponent(e.image) === record[3]));
  const names = (matchesRecord && record[2]) || posterNames(e);
  return names.map((raw, index) => {
    const name = raw.replace(/^(?:[1-9１-９][0-9０-９]*|一|乙|兩|二|三)\s*張\s*/, '')
      .replace(/海報\s*(?:[1-9１-９][0-9０-９]*|一|乙|兩|二|三)\s*張$/, '海報').trim() || raw;
    // 尺寸只換位置，不忽略不同尺寸或把未標尺寸當成 A3
    const text = groupKey(name).replace(/海報特典$/, '海報');
    const size = text.match(/[ab]\d(?!\d)(?:尺寸)?/);
    const base = size ? text.replace(size[0], '') : text;
    const unnamed = /^(?:限量|電影|限定|特典|獨家|特殊工藝|工藝|紀念|入場)*海報(?:場|\d組\d張)?$/.test(base);
    const separate = unnamed || /款式不同|不同款式/.test(e.description);
    const key = JSON.stringify([title(e), base, size?.[0].slice(0, 2), separate ? e.id : null]);
    let art = null;
    if (matchesRecord && record[6 + index] && ['gift', 'announcement'].includes(e.imageKind)) {
      art = {url: e.image, source: e.source, width: record[4], height: record[5], rect: record[6 + index]};
    } else if (!record && names.length === 1 && e.imageKind === 'gift' && safe &&
               !e.image.includes('/anniversary/') && !(e.source === 'spot' && e.sessions === '一般場次特典套票')) {
      art = {url: e.image, source: e.source};
    }
    return {...e, name, key, art, unnamed, poster: index, multiple: names.length > 1, showGift: names.length > 1 || raw !== name};
  });
}

function catalogue(events) {
  const covers = movieCovers(events);
  const items = events.flatMap(designs);
  // 篩選只改變可查的活動，同款仍可看其他影城已核對的圖樣，圖下標明出處
  const pictures = new Map();
  // 優先獨立圖，再選海報短邊足以填滿約 320px 明細的較小公告
  const size = art => art.rect ? Math.min(320, art.rect[2], art.rect[3]) : Infinity;
  for (const {art, key} of items) {
    if (!art) continue;
    const current = pictures.get(key);
    if (!current || size(art) > size(current) || (size(art) === size(current) && art.width < current.width)) {
      pictures.set(key, art);
    }
  }
  for (const item of items) {
    item.cover = covers.get(title(item));
    item.art = pictures.get(item.key);
  }
  return items;
}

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
  const entries = posters.filter(e => matches(e, words)).sort(order);
  if (filtered) return entries;
  const candidates = entries.filter(e => (e.dates.length || (e.start && e.end)) && e.cover);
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
  if (s.status === 'stopped') return '已停止同步';
  if (s.status === 'error') return '更新失敗';
  if (s.status === 'partial') return '部分更新';
  if (delayed(s.lastSuccessAt)) return '更新延遲';
  return '已更新';
}

function openDialog(dialog) {
  if (!$('dialog[open]')) {
    document.body.style.setProperty('--scrollbar', innerWidth - document.documentElement.clientWidth + 'px');
  }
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
    const note = (manual ? '，其中 ' + manual + ' 筆人工核對' : '') + (s.id === 'taipei' ? '，排程僅比對圖文清單' : '') +
      (s.id === 'mld' ? '，排程僅比對官方商店的特別場，一般特典請看官網' : '') +
      (s.status === 'stopped' ? '，請直接查看官網' : '');
    item.append(label, record, element('small', last + note));
    list.append(item);
  }
  openDialog($('#sources'));
}

function refreshTime() {
  const stale = delayed(snapshot.generatedAt);
  $('#stale').hidden = !stale;
  $('#updated').textContent = taipei(snapshot.generatedAt).slice(5) + ' 更新';
  const count = snapshot.sources.filter(s => !['已更新', '已停止同步'].includes(sourceState(s))).length;
  $('#sources-label').textContent = count ? count + ' 家影城待更新' : '資料來源';
  $('#status').classList.toggle('delayed', !!count);
  if (today !== localDay() && !$('dialog[open]')) {
    today = localDay();
    render();
  }
}

function crop(art, img, mode) {
  const [x, y, w, h, rotation] = art.rect;
  const frame = element('span', '', 'crop');
  frame.style.aspectRatio = w + '/' + h;
  if (mode === 'full') frame.style.width = Math.max(w, 520) + 'px';
  else if (mode === 'detail') frame.style.maxWidth = (w / h * 54) + 'dvh';
  else frame.style.maxWidth = Math.min(100, w / h * 100 * 4 / 3) + '%';
  img.style.width = 100 * art.width / w + '%';
  img.style.left = -100 * x / w + '%';
  img.style.top = -100 * y / h + '%';
  if (rotation) {
    img.style.transformOrigin = 100 * (x + w / 2) / art.width + '% ' + 100 * (y + h / 2) / art.height + '%';
    img.style.transform = 'rotate(' + rotation + 'deg)';
  }
  frame.append(img);
  return frame;
}

const near = new IntersectionObserver(entries => {
  for (const {isIntersecting, target} of entries) {
    if (!isIntersecting) continue;
    near.unobserve(target);
    const img = target.querySelector('.poster');
    img.src = img.dataset.src;
  }
});

function fallback(box, message) {
  const mark = element('img');
  mark.src = './ticket.svg';
  mark.alt = '';
  box.classList.add('missing');
  box.replaceChildren(mark, element('span', message));
}

function photo(e, mode) {
  const box = element('span', '', 'art');
  const {art} = e;
  if (!art) {
    fallback(box, '暫無海報圖');
    return box;
  }
  const img = element('img', '', 'poster');
  img.alt = mode === 'card' ? '' : e.movie + ' ' + e.name;
  img.decoding = 'async';
  img.referrerPolicy = 'no-referrer';
  img.onerror = () => fallback(box, '圖片暫時無法載入');
  if (art.rect) {
    // 圖片載入前先限制範圍，官網換版時也不能短暫露出整張公告
    img.style.visibility = 'hidden';
    img.onload = () => {
      if (img.naturalWidth !== art.width || img.naturalHeight !== art.height) {
        fallback(box, '圖樣待確認');
      } else {
        img.style.visibility = 'visible';
      }
    };
  }
  const picture = art.rect ? crop(art, img, mode) : img;
  if (mode === 'group' || mode === 'detail') {
    const open = element('button');
    open.setAttribute('aria-label', '放大' + e.name);
    open.setAttribute('aria-haspopup', 'dialog');
    open.append(picture, icon('zoom'));
    open.onclick = () => {
      $('#photo-caption').textContent = img.alt + ' · ' + sources.get(art.source).name;
      $('#photo .dialog-content').replaceChildren(photo(e, 'full'));
      openDialog($('#photo'));
    };
    box.append(open);
  } else {
    box.append(picture);
  }
  if (mode === 'card' || mode === 'group') {
    img.dataset.src = art.url;
    near.observe(box);
  } else {
    img.src = art.url;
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
  if (e.art) $('#preview').append(element('p', e.name + ' · 圖源 ' + sources.get(e.art.source).name));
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
  showReports(e);
  openDialog(detail);
}

const reportsUrl = 'https://ufajfsbgzbflhimjyvxu.supabase.co/functions/v1/reports';
const reportStatus = $('#report-status');
const reportForm = $('#report-form');
let reporting, widget, turnstileReady, turnstilePolicy;

function clearWidget() {
  if (widget !== undefined) window.turnstile.remove(widget);
  widget = undefined;
}
detail.addEventListener('close', () => {
  reporting = undefined;
  clearWidget();
});

// 只收活動期間內且明列分店的公告，分店不明時無法分辨是哪裡發完
function showReports(e) {
  const venues = e.venues.filter(name => !name.startsWith('全台'));
  $('#reports').hidden = phase(e) !== 'recent' || !venues.length;
  reporting = undefined;
  clearWidget();
  if ($('#reports').hidden) return;
  // 每次開啟都是新的物件，重開同一活動時舊流程就會失效
  const session = {e};
  reporting = session;
  const select = $('#report-venue');
  select.replaceChildren(...(venues.length > 1 ? [new Option('選擇分店', '')] : []), ...venues.map(name => new Option(name, name)));
  reportForm.disabled = false;
  reportStatus.textContent = '';
  readReports(session, 'default');
}

async function readReports(session, cache) {
  const {e} = session;
  const list = $('#report-list');
  list.replaceChildren(element('li', '正在讀取回報…'));
  let lines;
  try {
    const response = await fetch(reportsUrl + '?event=' + encodeURIComponent(e.id), {
      signal: AbortSignal.timeout(10000), credentials: 'omit', redirect: 'error', cache,
    });
    if (!response.ok) throw new Error('讀取失敗');
    const rows = (await response.json()).reports.filter(r => r.poster === e.poster && e.venues.includes(r.venue) &&
      typeof r.soldOut === 'boolean' && Number.isSafeInteger(r.reports) && r.reports > 0);
    lines = groupBy(rows.sort((a, b) => b.latest.localeCompare(a.latest)), r => r.venue).map(group => {
      const texts = group.map(r => {
        const what = r.soldOut ? '已發完' : '還有';
        return r.reports > 1 ? r.reports + ' 筆回報' + what + '，最近 ' + taipei(r.latest).slice(5) :
          '有人回報' + what + '，尚待更多確認，' + taipei(r.latest).slice(5);
      });
      const item = element('li');
      item.append(element('strong', group[0].venue), ...texts.map(text => element('span', text)));
      return item;
    });
    if (!lines.length) lines = [element('li', '近 7 天沒有回報')];
  } catch {
    lines = [element('li', '暫時無法讀取網友回報')];
  }
  if (reporting === session) list.replaceChildren(...lines);
}

// 按下回報才載入驗證程式，只看資料的人不會連到 Cloudflare
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve();
  turnstileReady ||= new Promise((resolve, reject) => {
    const address = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
    turnstilePolicy ||= window.trustedTypes?.createPolicy('turnstile', {createScriptURL: () => address});
    const script = element('script');
    script.src = turnstilePolicy ? turnstilePolicy.createScriptURL('') : address;
    const fail = () => {
      clearTimeout(timer);
      // 清掉失敗紀錄，下次按回報可重試
      turnstileReady = undefined;
      // 逾時後才到的舊程式不得影響新的載入
      script.onload = script.onerror = null;
      script.remove();
      reject(new Error('驗證程式載入失敗'));
    };
    const timer = setTimeout(fail, 15000);
    script.onload = () => {
      clearTimeout(timer);
      resolve();
    };
    script.onerror = fail;
    document.head.append(script);
  });
  return turnstileReady;
}

async function sendReport(session, venue, soldOut, token) {
  const {e} = session;
  let text = '回報沒有送出，請稍後再試';
  try {
    const response = await fetch(reportsUrl, {
      method: 'POST', signal: AbortSignal.timeout(20000), credentials: 'omit', redirect: 'error',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({event: e.id, venue, poster: e.poster, soldOut, token}),
    });
    if (response.ok) text = '已收到回報，謝謝';
    else if (response.status === 429) text = '今天的回報次數已達上限';
    else if (response.status === 422) text = '這個活動目前不開放回報';
    if (response.ok && reporting === session) readReports(session, 'reload');
  } catch {
    // 逾時或斷線時沿用未送出的提示
  }
  if (reporting !== session) return;
  clearWidget();
  reportForm.disabled = false;
  reportStatus.textContent = text;
}

reportForm.onclick = async ({target}) => {
  const session = reporting;
  if (!target.dataset.soldOut || !session) return;
  const venue = $('#report-venue').value;
  if (!venue) {
    reportStatus.textContent = '請先選擇分店';
    $('#report-venue').focus();
    return;
  }
  const failed = () => {
    if (reporting !== session) return;
    clearWidget();
    reportForm.disabled = false;
    reportStatus.textContent = '無法確認不是機器人，請稍後再試';
  };
  reportForm.disabled = true;
  reportStatus.textContent = '正在確認不是機器人…';
  try {
    await loadTurnstile();
    if (reporting !== session) return;
    widget = window.turnstile.render('#report-check', {
      sitekey: '0x4AAAAAAHHmI_4b0OXW3mVD', action: 'report', language: 'zh-tw', size: 'flexible',
      theme: document.documentElement.dataset.theme,
      callback: token => {
        if (reporting !== session) return;
        reportStatus.textContent = '正在送出…';
        sendReport(session, venue, target.dataset.soldOut === 'true', token);
      },
      'error-callback': failed, 'timeout-callback': failed, 'unsupported-callback': failed,
    });
  } catch {
    failed();
  }
};

function thumbnail(e, mode) {
  const thumb = element('span', '', 'thumb');
  thumb.append(photo(e, mode));
  if (mode === 'group' && e.art) thumb.append(element('small', '圖源 ' + sources.get(e.art.source).name));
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
  open.append(element('span', '查看' + e.movie + '，' + e.name + '，', 'accessible'));
  open.dataset.eventId = e.id;
  open.onclick = () => showDetail(e);
  const meta = element('span', name, 'meta');
  if (e.week) meta.append(element('strong', '第 ' + e.week + ' 週'));
  const venues = e.venues.join('、');
  if (venues && venues !== name) {
    meta.append(element('small', e.venues.length > 4 ? '查看 ' + e.venues.length + ' 間分店' : venues));
  }
  open.append(meta, fact('適用場次', e.sessions || '場次待確認', 'session'),
    fact('適用日期', datesLabel(e), 'calendar'),
    fact('領取方式', (e.showGift ? e.gift + '｜' : '') + e.description, 'redemption'), icon('arrow'));
  return open;
}

function posterGroup(entries, id) {
  const group = element('div', '', 'gift');
  const first = entries[0];
  const heading = element('h3', first.name);
  heading.id = id;
  group.setAttribute('role', 'group');
  group.setAttribute('aria-labelledby', id);
  const list = element('div');
  list.append(...entries.map(offer));
  group.append(heading, thumbnail(first, 'group'), list);
  return group;
}

// 以封面或清單列的可見範圍為起點，卡片開關共用同一段路徑
function cardFrames(origin) {
  const rect = origin.getBoundingClientRect();
  const card = filmDialog.getBoundingClientRect();
  const x = rect.left + rect.width / 2 - (card.left + card.width / 2);
  const y = (Math.max(0, rect.top) + Math.min(innerHeight, rect.bottom)) / 2 - (card.top + card.height / 2);
  const scale = Math.min(.65, rect.width / card.width, rect.height / card.height);
  return [
    {transform: `translate(${x}px, ${y}px) scale(${scale})`, opacity: 0},
    {transform: 'translate(0, 0) scale(1)', opacity: 1},
  ];
}

// 沙粒只吹一陣就停，不持續播放，減少動態時完全不畫
function wind(box) {
  const canvas = element('canvas', '', 'wind');
  canvas.setAttribute('aria-hidden', 'true');
  const pen = canvas.getContext('2d');
  box.prepend(canvas);
  let grains = [], left = 0, frame = 0, last;
  function draw(now) {
    const step = Math.min(50, now - (last ?? now));
    const {clientWidth: width, clientHeight: height} = canvas;
    last = now;
    left -= step;
    if (left > 0 && grains.length < Math.min(70, width / 12)) {
      grains.push({x: Math.random() * width, y: height * (.62 + Math.random() * .34), age: 0,
        life: 900 + Math.random() * 1300, speed: .04 + Math.random() * .1, size: .5 + Math.random() * .7});
    }
    // 視窗可能剛縮小，依畫布實際大小清除才不會殘留
    const scale = pen.getTransform().a;
    pen.clearRect(0, 0, canvas.width / scale, canvas.height / scale);
    grains = grains.filter(g => g.age + step < g.life);
    for (const g of grains) {
      g.age += step;
      g.x += g.speed * step;
      g.y -= Math.sin(g.age / 260) * g.speed * step * .22 + step * .004;
      pen.globalAlpha = Math.sin(g.age / g.life * Math.PI) * .75;
      pen.fillRect(g.x, g.y, g.size * (1 + g.speed * 9), g.size);
    }
    frame = left > 0 || grains.length ? requestAnimationFrame(draw) : 0;
  }
  return duration => {
    if (reducedMotion.matches) return;
    const width = Math.round(canvas.clientWidth * devicePixelRatio);
    const height = Math.round(canvas.clientHeight * devicePixelRatio);
    // 重設尺寸會清空畫布，大小相同就保留吹到一半的沙粒
    if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, {width, height});
    pen.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    pen.fillStyle = getComputedStyle(canvas).color;
    left = Math.max(left, duration);
    if (frame) return;
    last = undefined;
    frame = requestAnimationFrame(draw);
  };
}
const breeze = wind($('header'));
const filmBreeze = wind($('#film .dialog-head'));

let cardMotion;
function showFilm(toggle, entries, gifts) {
  $('#film-title').textContent = toggle.textContent;
  $('#film-count').textContent = gifts.length + ' 項海報特典';
  const cover = entries[0].cover;
  if (cover) $('#film-cover').append(thumbnail({art: cover}, 'card'));
  if (entries.some(e => e.unnamed)) {
    offers.append(element('p', '部分海報款名待確認，分開列出各筆公告'));
  }
  offers.append(...gifts.map((group, i) => posterGroup(group, 'gift-' + i)));
  toggle.focus({preventScroll: true});
  openDialog(filmDialog);
  if (reducedMotion.matches) return;
  filmBreeze(700);
  const summary = toggle.closest('.summary');
  const origin = results.classList.contains('wall') ? summary.querySelector('.thumb') : summary;
  cardMotion = filmDialog.animate(cardFrames(origin), {duration: 280, easing: 'cubic-bezier(.2,.8,.22,1)'});
}

// close 事件會延後派發，須在下次開啟前同步清除舊內容
function closeFilm() {
  filmDialog.close();
  cardMotion?.cancel();
  cardMotion = undefined;
  filmDialog.classList.remove('closing');
  offers.inert = false;
  for (const box of filmDialog.querySelectorAll('.art')) near.unobserve(box);
  $('#film-cover').replaceChildren();
  offers.replaceChildren();
}

function dismiss(dialog) {
  if (dialog !== filmDialog) return dialog.close();
  if (!cardMotion || reducedMotion.matches) return closeFilm();
  if (dialog.classList.contains('closing')) return;
  dialog.classList.add('closing');
  dialog.querySelector('.close').focus({preventScroll: true});
  offers.inert = true;
  // 中途點背景時從當前進度倒放，直到縮回原位才解除背景鎖定
  cardMotion.onfinish = closeFilm;
  cardMotion.playbackRate = -1.5;
  cardMotion.play();
}

function movieRow(entries, index) {
  const row = element('article');
  const summary = element('div', '', 'summary');
  const heading = element('h2');
  const toggle = element('button', film(entries[0]));
  const gifts = groupBy([...entries].sort(order), e => e.key);
  toggle.dataset.movie = title(entries[0]);
  toggle.setAttribute('aria-haspopup', 'dialog');
  toggle.setAttribute('aria-controls', filmDialog.id);
  toggle.onclick = () => showFilm(toggle, entries, gifts);
  heading.append(toggle);
  const badge = element('span', gifts.length + ' 項海報', 'expand');
  badge.id = 'total-' + index;
  badge.append(icon('arrow'));
  toggle.setAttribute('aria-describedby', badge.id);
  summary.append(thumbnail({art: entries[0].cover}, 'card'), heading, badge);
  row.append(summary);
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
  $('#count').textContent = '共 ' + movies.length + ' 部電影 · ' + new Set(entries.map(e => e.id)).size + ' 筆活動';
  $('#date-text').textContent = date.value ? dayLabel(date.value, true) : '選擇日期';
  for (const button of $('#periods').children) {
    button.setAttribute('aria-pressed', String(!date.value && button.dataset.period === period));
  }
  const focused = document.activeElement?.dataset.movie;
  near.disconnect();
  results.replaceChildren(...movies.map(movieRow));
  if (focused) {
    const target = [...results.querySelectorAll('button')].find(b => b.dataset.movie === focused);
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
    // 手動更新期間仍可開啟電影，等使用者看完才一起替換資料與原本的焦點目標
    while ($('dialog[open]')) {
      await new Promise(resolve => document.addEventListener('close', resolve, {capture: true, once: true}));
    }
    posters = catalogue(next.events);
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
      for (const button of document.querySelectorAll('#periods button, .switcher button')) button.disabled = false;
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
for (const button of document.querySelectorAll('.switcher button')) {
  button.onclick = () => {
    if (button.getAttribute('aria-pressed') === 'true') return;
    const wall = button.id === 'as-wall';
    $('#as-wall').setAttribute('aria-pressed', String(wall));
    $('#as-list').setAttribute('aria-pressed', String(!wall));
    results.classList.toggle('wall', wall);
  };
}
date.onchange = () => {
  period = 'recent';
  render();
};
for (const button of $('#periods').children) {
  button.onclick = () => {
    period = button.dataset.period;
    date.value = '';
    render();
    breeze(900);
  };
}
refresh.onclick = load;
$('#reset').onclick = reset;
$('#status').onclick = showSources;
$('#theme').addEventListener('click', () => breeze(1400));
function onBackdrop(dialog, event) {
  if (event.target !== dialog) return false;
  const rect = dialog.getBoundingClientRect();
  return event.clientX < rect.left || event.clientX > rect.right ||
    event.clientY < rect.top || event.clientY > rect.bottom;
}

for (const dialog of document.querySelectorAll('dialog')) {
  dialog.querySelector('.close').onclick = () => dismiss(dialog);
  // 按下和放開都在遮罩上才關閉，避免從卡片內拖曳到外面時誤關
  let outside = false;
  dialog.onpointerdown = event => { outside = onBackdrop(dialog, event); };
  dialog.onclick = event => {
    if (outside && onBackdrop(dialog, event)) dismiss(dialog);
    outside = false;
  };
  dialog.onclose = refreshTime;
}
filmDialog.oncancel = event => {
  event.preventDefault();
  dismiss(filmDialog);
};
// 2026/12/22 核對官網片介，按電影版本補足單片主視覺，來源見 docs/SOURCES.md
const filmPosters = [
  ['跑趴男孩', 'showtimes', 'https://assets.showtimes.com.tw/images/8192c643dfd74f49ca94f3bb296f8836.jpg'],
  ['沙丘：第三部', 'showtimes', 'https://assets.showtimes.com.tw/images/a46496fc4ebd88cae114f8bb585f8aa6.jpg'],
  ['復仇者聯盟：末日崛起', 'showtimes', 'https://assets.showtimes.com.tw/images/6c2a85a3f82a3419a71fcdaed9c40432.jpg'],
  ['哥吉拉-0.0 黑白版', 'showtimes', 'https://assets.showtimes.com.tw/images/6f2098370bb94b4b6f68cde7d7004911.jpg'],
  ['我就是洛基', 'showtimes', 'https://assets.showtimes.com.tw/images/ce62709aa9c05616e467155de945c1ad.jpg'],
  ['袒裎相見', 'showtimes', 'https://assets.showtimes.com.tw/images/aedff49d1952077f635a9c3756071d32.jpg'],
  ['暴戾夜2', 'showtimes', 'https://assets.showtimes.com.tw/images/fe36f778e68e421fc34e3dbe516499f5.jpg'],
  ['神隱少女', 'showtimes', 'https://assets.showtimes.com.tw/images/afd8ec0e6ceca38c044fcdba511a9afb.jpg'],
  ['神隱少女 25 週年', 'showtimes', 'https://assets.showtimes.com.tw/images/afd8ec0e6ceca38c044fcdba511a9afb.jpg'],
  ['庫洛魔法使 劇場版：被封印的卡片', 'showtimes', 'https://assets.showtimes.com.tw/images/0af9088c346ed4b9e19f731b644b29d7.jpg'],
  ['歡迎光臨魔法秘境', 'showtimes', 'https://assets.showtimes.com.tw/images/c944d5c226866154abc551dc7c33658f.jpg'],
  ['飢餓遊戲：黎明收割', 'showtimes', 'https://assets.showtimes.com.tw/images/ef4cd8ae8f0e4028164ade5762df806f.jpg'],
  ['哥吉拉-0.0', 'showtimes', 'https://assets.showtimes.com.tw/images/d69301e966f687093a96c1f8f318cfe8.jpg'],
  ['東京教父：4K數位修復版', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202012/movie20201215.jpg'],
  ['無用之人', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202701/movie20270103.jpg'],
  ['深夜的戀人們', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202701/movie20270102.jpg'],
  ['泡泡糖女孩', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202612/movie20261209.jpg'],
  ['南國再見，南國', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202612/movie20261206.jpg'],
  ['海上花', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202612/movie20261204.jpg'],
  ['千禧曼波', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202612/movie20261205.jpg'],
  ['黑球', 'spot', 'https://www.spot-hs.org.tw/movie/movie_images/202610/movie20261017.jpg'],
  ['蜂蜜幸運草', 'taipei', 'https://www.spot.org.tw/movies/202611/all/Honey.jpg'],
  ['橫道世之介', 'taipei', 'https://www.spot.org.tw/movies/202602/all/Yonosuke.jpg'],
  ['Jim Queen：肌情四射', 'chiayi', 'https://www.3d-movies.tw/upload/movies/S_20261021073941czvo.png'],
  ['悲傷熱帶', 'chiayi', 'https://www.3d-movies.tw/upload/movies/S_20261118110123hc2e.png'],
  ['暴雪', 'mld', 'https://mldcinema.com.tw/Upload/CMA/Movie/Paper/2026111816324257.jpg'],
  ['五月天 5525 大電影：昨日重現', 'ambassador', 'https://www.ambassador.com.tw/assets/img/movies/MAYDAYLANDEncoreofYesterday_180x270_Poster.jpg'],
];

const anniversaryCovers = new Map([
  ['遮蔽的天空', [14, 17, 274, 396]],
  ['俘虜', [327, 17, 275, 396]],
  ['裸體午餐', [641, 17, 274, 396]],
  ['末代皇帝：4K經典數位修復', [963, 27, 255, 381]],
]);

// 2026/12/22 核對官網，按事件記錄片名、贈品原文、各款名稱、圖址、原圖寬高與各款範圍
// 範圍為原圖左、上、寬、高與可選的校正角度，保留圖內樣張標記
const reviewed = new Map([
  ['broadway-3515', ['哥吉拉 -𝟬.𝟬', '特殊工藝 A3 最終限定海報', ['王者基多拉｜特殊工藝 A3 最終限定海報'],
    'https://www.broadway-cineplex.com.tw/img_web/news/20261216155149.png', 1190, 1684, [60, 708, 373, 530]]],
  ['broadway-3529', ['飢餓遊戲：黎明收割', 'A3抽籤日角色款海報', ['抽籤日角色款 A3 海報（圖 1）', '抽籤日角色款 A3 海報（圖 2）'],
    'https://www.broadway-cineplex.com.tw/img_web/news/20261216160858.jpg', 1131, 1600, [157, 682, 392, 555], [583, 682, 392, 555]]],
  ['broadway-3530', ['神隱少女', '恢復元氣A3特典海報', null,
    'https://www.broadway-cineplex.com.tw/img_web/news/20261209150223.jpg', 1131, 1600, [80, 397, 971, 686]]],
  ['broadway-3533', ['庫洛魔法使 劇場版：被封印的卡片', '電影主視覺海報〔小櫻&小狼〕', ['電影主視覺海報〔小櫻&小狼〕 A3'],
    'https://www.broadway-cineplex.com.tw/img_web/news/20261216155654.jpg', 1240, 1754, [109, 589, 491, 694]]],
  ['broadway-3542', ['復仇者聯盟：末日崛起', '制霸款 A3海報', ['制霸款 A3 海報'],
    'https://www.broadway-cineplex.com.tw/img_web/news/20261211152942.jpg', 2480, 3508, [674, 1272, 1133, 1676]]],
  ['broadway-3543', ['沙丘：第三部', '保羅亞崔迪特典 海報', ['保羅亞崔迪特典 A3 海報'],
    'https://www.broadway-cineplex.com.tw/img_web/news/20261216155435.jpg', 2480, 3508, [701, 1722, 1076, 1524]]],
  ['chiayi-12359cd0303e89ce', ['沙丘：第三部', '命運對峙 特殊印刷海報', ['命運對峙 特殊印刷海報'],
    'https://www.3d-movies.tw/upload/other/1216 沙丘3(環球獨家).jpg', 960, 1200, [280, 280, 409, 578]]],
  ['chiayi-180c895f1ea7f1e3', ['沙丘：第三部', '保羅亞崔迪特典海報', ['保羅亞崔迪特典 A3 海報'],
    'https://www.3d-movies.tw/upload/other/1215 沙丘3.jpg', 1080, 1080, [375, 531, 330, 468]]],
  ['chiayi-27b17a4d582f1c44', ['悲傷熱帶', 'A3國際版原文海報', null,
    'https://www.3d-movies.tw/upload/other/1218 悲傷熱帶.jpg', 960, 1200, [56, 159, 432, 613]]],
  ['chiayi-3d4f97a7d2f4c923', ['悲傷熱帶', 'A3電影角色海報', ['A3 電影角色海報（圖 1）', 'A3 電影角色海報（圖 2）', 'A3 電影角色海報（圖 3）'],
    'https://www.3d-movies.tw/upload/other/1211 悲傷熱帶.jpg', 1200, 1200, [97, 282, 317, 448], [433, 282, 317, 448], [770, 282, 317, 448]]],
  ['chiayi-3dee08d0bf585209', ['飢餓遊戲：黎明收割', '黑密契插畫款花卉香氛海報', ['黑密契插畫款花卉香氛 A3 海報'],
    'https://www.3d-movies.tw/upload/other/1211 飢餓遊戲.jpg', 1080, 1080, [99, 366, 366, 519]]],
  ['chiayi-69976dfa0ab0322f', ['飢餓遊戲：黎明收割', 'A3抽籤日角色款海報', ['抽籤日角色款 A3 海報（圖 1）', '抽籤日角色款 A3 海報（圖 2）'],
    'https://www.3d-movies.tw/upload/other/1218 飢餓遊戲.jpg', 960, 1200, [190, 472, 261, 370], [510, 472, 261, 370]]],
  ['chiayi-7300cf25ae045109', ['神隱少女', '不要吃太多 A3 海報及當週特典海報各 1 張', ['不要吃太多 A3 特殊印刷海報', '恢復元氣 A3 特典海報'],
    'https://www.3d-movies.tw/upload/other/12_13(1).png', 1200, 1200, [240, 429, 283, 401], [545, 466, 460, 325]]],
  ['chiayi-7dfb1ab05983405c', ['復仇者聯盟：末日崛起', 'A3 制霸款 海報', ['制霸款 A3 海報'],
    'https://www.3d-movies.tw/upload/other/958142238_17995776906119728_2710348475826352372_n.jpg', 960, 1200, [272, 405, 417, 617]]],
  ['chiayi-8112746b84cd21c8', ['哥吉拉-0.0', '特殊工藝 A3 海報(哥吉拉)', ['哥吉拉特殊工藝 A3 海報'],
    'https://www.3d-movies.tw/upload/other/1211 哥吉拉-0_0.jpg', 960, 1200, [119, 538, 292, 200]]],
  ['chiayi-87e48bfefd0b9377', ['哥吉拉-0.0', '特殊工藝 A3 海報', ['黑白版特殊工藝 A3 海報'],
    'https://www.3d-movies.tw/upload/other/工作區域 91213.png', 960, 1200, [327, 375, 324, 475]]],
  ['chiayi-8b2c82588fdc5343', ['歡迎光臨魔法秘境', '奇幻啟程 環球獨家特典海報', null,
    'https://www.3d-movies.tw/upload/other/工作區域 21115(1).png', 1200, 1200, [262, 450, 300, 443]]],
  ['chiayi-90078d26151510c9', ['庫洛魔法使 被封印的卡片', '電影主視覺海報 [小櫻&小狼]', ['電影主視覺海報〔小櫻&小狼〕 A3'],
    'https://www.3d-movies.tw/upload/other/1218 庫洛魔法使.jpg', 960, 1200, [110, 386, 354, 501]]],
  ['chiayi-a3fd08ea8c648092', ['庫洛魔法使 被封印的卡片', '電影限定海報 [小櫻&小可]', ['電影限定海報〔小櫻&小可〕 A3'],
    'https://www.3d-movies.tw/upload/other/1211 庫洛魔法使.jpg', 960, 1200, [161, 285, 638, 451]]],
  ['chiayi-ac8d5a2015f59d90', ['神隱少女', '恢復元氣 A3 特典海報', null,
    'https://www.3d-movies.tw/upload/other/1211 神隱少女.jpg', 731, 914, [74, 219, 583, 412]]],
  ['chiayi-be5b575719732fbf', ['沙丘3', '命運對峙 海報', ['命運對峙 特殊印刷海報'],
    'https://www.3d-movies.tw/upload/other/FB (2)(1).png', 1200, 1200, [375, 146, 459, 651]]],
  ['chiayi-c8fd2496d5dc384e', ['哥吉拉-0.0', '王者基多拉｜特殊工藝 A3 最終限定海報', ['王者基多拉｜特殊工藝 A3 最終限定海報'],
    'https://www.3d-movies.tw/upload/other/1218 哥吉拉-0_0.jpg', 960, 1200, [152, 518, 228, 324]]],
  ['chiayi-d01e6a29f959a256', ['沙丘：第三部', '荃妮特典海報', ['荃妮 A3 海報'],
    'https://www.3d-movies.tw/upload/other/1222沙丘3.jpg', 1080, 1080, [375, 531, 330, 468]]],
  ['chiayi-f5c7707adc008828', ['暴戾夜2', '前導款A3海報特典', null,
    'https://www.3d-movies.tw/upload/other/1211 暴戾夜2.jpg', 1200, 1200, [561, 586, 370, 525]]],
  ['chiayi-f96f6b559958abab', ['Jim Queen：肌情四射', 'JIM QUEEN：肌情四射 - 辣寶貝集結款A3海報', null,
    'https://www.3d-movies.tw/upload/other/1211 肌情四射.jpg', 1080, 1080, [390, 542, 303, 427]]],
  ['mld-1299', ['悲傷熱帶', 'A3國際版原文海報', null, 'https://mldcinema.com.tw/Upload/CMA/Act/2026121616085229.jpg', 1920, 1080, [71, 44, 551, 780]]],
  ['mld-1301', ['飢餓遊戲：黎明收割', 'A3抽籤日角色款海報', ['抽籤日角色款 A3 海報（圖 1）', '抽籤日角色款 A3 海報（圖 2）'],
    'https://mldcinema.com.tw/Upload/CMA/Act/2026121616100267.jpg', 1920, 1080, [915, 99, 454, 645], [1393, 99, 455, 645]]],
  ['mld-1303', ['暴雪', 'A3故事版原文海報', null, 'https://mldcinema.com.tw/Upload/CMA/Act/2026121616370141.jpg', 1200, 1200, [400, 251, 400, 566]]],
  ['mld-shop-linda-2027', ['琳達！琳達！', '追尋之路 A3 海報', null,
    'https://shoplineimg.com/58a51cc859d524172900036d/6b29ed6d5e1d23000f45d32f/2000x.png', 2000, 2500, [451, 534, 1099, 1546]]],
  ['mld-1306', ['黑球', '妮妮款A3海報', null, 'https://mldcinema.com.tw/Upload/CMA/Act/2026121616393031.jpg', 2250, 2812, [607, 510, 1036, 1453]]],
  ['spot-26ca298da42496fa', ['南國再見，南國', '侯導題字・火車版 工藝特典海報', ['侯導題字・火車版 典藏工藝 A3 海報'],
    'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic002.jpg', 1240, 354, [923, 126, 310, 219]]],
  ['spot-6f0d5688e35be151', ['千禧曼波', '工藝特典海報', ['典藏工藝 A3 海報'],
    'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic002.jpg', 1240, 354, [268, 126, 310, 219]]],
  ['spot-76fee14ed87718be', ['東京教父：4K數位修復版', 'A3特殊原畫版本海報', null,
    'https://www.spot-hs.org.tw/news/images/202612/events20261230.jpg', 800, 800, [40, 540, 331, 234]]],
  ['spot-79eebd198af90575', ['南國再見，南國', '侯導題字・夜車版 工藝特典海報', ['侯導題字・夜車版 典藏工藝 A3 海報'],
    'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic002.jpg', 1240, 354, [595, 126, 310, 219]]],
  ['spot-7f9f63c9d84a2505', ['深夜的戀人們', '特典海報', ['深夜散步 A3 海報'],
    'https://www.spot-hs.org.tw/news/images/202612/events20261228.jpg', 800, 1131, [147, 240, 506, 718]]],
  ['spot-a33f3df54192fa84', ['無用之人', '特典海報', ['A3 紀念海報'],
    'https://www.spot-hs.org.tw/news/images/202612/events20261232.jpg', 800, 800, [444, 277, 336, 474]]],
  ['spot-b80c28d591d8348c', ['海上花', '工藝特典海報', ['典藏工藝 A3 海報'],
    'https://www.spot-hs.org.tw/anniversary/anniversary2026/pic002.jpg', 1240, 354, [8, 8, 242, 337]]],
  ['spot-poster-20261234', ['即使媽媽已經不在了', 'A3 原文紀念海報 1 張', null,
    'https://www.spot-hs.org.tw/news/images/202612/events20261234.jpg', 800, 800, [103, 331, 233, 331, 10]]],
  ['spot-poster-20261237', ['跑趴男孩', '聖誕場限定海報 1 張', null,
    'https://www.spot-hs.org.tw/news/images/202612/events20261237.jpg', 800, 1000, [455, 498, 260, 367]]],
  ['taipei-2026-honey-main', ['蜂蜜幸運草', '主視覺款 A3 紀念海報', null,
    'https://www.spot.org.tw/news_events/images/2026_12_new18.jpg', 595, 595, [68, 289, 148, 211, 6.2]]],
  ['taipei-2026-honey-yu', ['蜂蜜幸運草', '小優款 A3 紀念海報', null,
    'https://www.spot.org.tw/news_events/images/2026_12_new18.jpg', 595, 595, [322, 360, 211, 148, -6.2]]],
  ['taipei-2026-mambo', ['千禧曼波', '典藏工藝 A3 海報', ['典藏工藝 A3 海報'],
    'https://www.spot.org.tw/news_events/images/2026_11_new11.jpg', 595, 744, [127, 199, 338, 239]]],
  ['taipei-2026-rotterdam', ['泡泡糖女孩', '鹿特丹影展特別版 A3 海報', null,
    'https://www.spot.org.tw/news_events/images/2026_12_new11.jpg', 595, 595, [390, 340, 156, 223]]],
  ['taipei-2026-south-singer', ['南國再見，南國', '歌女 A3 海報', null,
    'https://www.spot.org.tw/news_events/images/2026_12_new16.jpg', 595, 744, [147, 149, 301, 427]]],
  ['taipei-2026-south-train', ['南國再見，南國', '火車版典藏工藝 A3 海報', ['侯導題字・火車版 典藏工藝 A3 海報'],
    'https://www.spot.org.tw/news_events/images/2026_12_new14.jpg', 595, 744, [127, 158, 338, 239]]],
  ['taipei-2026-yokomichi', ['橫道世之介', '聖誕款 A3 原文紀念海報', null,
    'https://www.spot.org.tw/news_events/images/2026_12_new20.jpg', 595, 595, [222, 271, 295, 218]]],
  ['taipei-2027-swallowtail', ['燕尾蝶 4K全新修復版', 'A3 原文紀念海報', null,
    'https://www.spot.org.tw/news_events/images/2027_01_new01.jpg', 595, 595, [345, 235, 220, 311]]],
  ['uch-10744552e0608c8d', ['神隱少女', '恢復元氣 A3 特典海報', null,
    'https://www.uch-movies.tw/upload/other/934446017_1485876470362866_29472389949453691_n.jpg', 960, 1200, [96, 286, 768, 543]]],
  ['uch-157da201b51e2908', ['暴戾夜2', '前導款 A3 海報', null,
    'https://www.uch-movies.tw/upload/other/1200X1200暴戾夜2(第二週特典)_兌.jpg', 1200, 1200, [560, 586, 371, 526]]],
  ['uch-1e7cf8e36eb48d03', ['暴戾夜2', '主視覺 A3 海報', null,
    'https://www.uch-movies.tw/upload/other/1200X1200暴戾夜2(首週特典)_兌.jpg', 1200, 1200, [560, 586, 371, 526]]],
  ['uch-21952085dae4ad5c', ['神隱少女', '不要吃太多 A3特殊印刷海報及當週特典海報各 1 張', ['不要吃太多 A3 特殊印刷海報', '永遠同在 A3 特典海報'],
    'https://www.uch-movies.tw/upload/other/特別場宣傳B1205(1).png', 1200, 1200, [294, 424, 283, 401], [619, 424, 283, 401]]],
  ['uch-370c12468ff06cde', ['庫洛魔法使 劇場版：被封印的卡片', 'A3 電影主視覺海報(小櫻&小狼)', ['電影主視覺海報〔小櫻&小狼〕 A3'],
    'https://www.uch-movies.tw/upload/other/929768434_2530962470643777_6636214083520634500_n.jpg', 960, 1200, [110, 386, 355, 501]]],
  ['uch-40fc2a3725ee1714', ['飢餓遊戲：黎明收割', 'A3 抽籤日角色款海報', ['抽籤日角色款 A3 海報（圖 1）', '抽籤日角色款 A3 海報（圖 2）'],
    'https://www.uch-movies.tw/upload/other/962846312_3015306812172832_3517145799426518666_n.jpg', 1200, 1200, [236, 439, 327, 463], [637, 439, 327, 463]]],
  ['uch-46fd13d1a6ecf646', ['沙丘：第三部', 'A3 保羅亞崔迪特典海報', ['保羅亞崔迪特典 A3 海報'],
    'https://www.uch-movies.tw/upload/other/933122622_1874651036913670_2055334904256858849_n.jpg', 1080, 1080, [374, 530, 332, 470]]],
  ['uch-5556769ffa10a6d6', ['沙丘：第三部', '命運對峙 特殊印刷海報', ['命運對峙 特殊印刷海報'],
    'https://www.uch-movies.tw/upload/other/S__71401790.jpg', 849, 1200, [249, 370, 342, 484]]],
  ['uch-5bac95c7295c3321', ['哥吉拉-0.0', '王者基多拉｜特殊工藝 A3 最終限定海報', ['王者基多拉｜特殊工藝 A3 最終限定海報'],
    'https://www.uch-movies.tw/upload/other/正式上映-第七周特典 (1).jpg', 939, 1200, [141, 518, 229, 324]]],
  ['uch-70d902a81d263721', ['飢餓遊戲：黎明收割', 'A3 黑密契插畫款花卉香氛海報', ['黑密契插畫款花卉香氛 A3 海報'],
    'https://www.uch-movies.tw/upload/other/934144323_2091207491854246_6159777874997026503_n.jpg', 1200, 1200, [109, 407, 408, 577]]],
  ['uch-7401cfd889144960', ['神隱少女', '永遠同在A3特典海報', null,
    'https://www.uch-movies.tw/upload/other/938566025_1494065059274868_7777913444888986261_n.jpg', 960, 1200, [239, 221, 483, 683]]],
  ['uch-7587db81534ccea1', ['神隱少女', '不要吃太多 A3 海報及當週特典海報各 1 張', ['不要吃太多 A3 特殊印刷海報', '恢復元氣 A3 特典海報'],
    'https://www.uch-movies.tw/upload/other/932397223_29464422163176759_2723368398772968457_n.jpg', 644, 644, [129, 230, 152, 216], [292, 250, 248, 175]]],
  ['uch-7cb937ac1f40cff3', ['庫洛魔法使 劇場版：被封印的卡片', '電影限定海報(小櫻&小可)', ['電影限定海報〔小櫻&小可〕 A3'],
    'https://www.uch-movies.tw/upload/other/932342705_1630683808217844_1374761347985019523_n.jpg', 960, 1200, [161, 285, 638, 452]]],
  ['uch-817d5b4823a23a1f', ['飢餓遊戲：黎明收割', 'A3特別限定款工藝海報', ['A3 特別限定款工藝海報（圖 1）', 'A3 特別限定款工藝海報（圖 2）'],
    'https://www.uch-movies.tw/upload/other/935413106_3037832423254336_1543328223031577446_n.jpg', 1200, 1200, [241, 447, 348, 493], [611, 447, 349, 493]]],
  ['uch-a088648a0aceef35', ['哥吉拉-0.0', '特殊工藝 A3 海報', ['黑白版特殊工藝 A3 海報'],
    'https://www.uch-movies.tw/upload/other/社群 (3).png', 960, 1200, [326, 374, 326, 477]]],
  ['uch-bb0d9f3127582533', ['沙丘3', '命運對峙 海報', ['命運對峙 特殊印刷海報'],
    'https://www.uch-movies.tw/upload/other/933195475_1596221519201399_8384089176519810605_n.jpg', 1200, 1200, [374, 146, 461, 652]]],
  ['uch-cab39acac5213662', ['哥吉拉-0.0', '特殊工藝 A3 海報(哥吉拉)', ['哥吉拉特殊工藝 A3 海報'],
    'https://www.uch-movies.tw/upload/other/932200537_977183215263217_5948819137470434383_n.jpg', 939, 1200, [113, 573, 306, 216]]],
  ['uch-cc25d3d7c133ff06', ['門當父不對之親家駕到', '前導款 A3 海報特典', null,
    'https://www.uch-movies.tw/upload/other/1200x1200門當父不對-(二週特典)_工作區域-1_0.jpg', 1200, 1200, [560, 585, 372, 527]]],
  ['uch-f3503ac359d4b2a9', ['復仇者聯盟：末日崛起', '制霸款A3海報', ['制霸款 A3 海報'],
    'https://www.uch-movies.tw/upload/other/1080x1350_官方.jpg', 960, 1200, [271, 404, 419, 619]]],
  ['venice-1056', ['庫洛魔法使 劇場版：被封印的卡片', '小櫻與小可電影限定海報', ['電影限定海報〔小櫻&小可〕 A3']]],
  ['venice-1062', ['哥吉拉-0.0 黑白版', '特殊工藝 A3 海報', ['黑白版特殊工藝 A3 海報']]],
  ['venice-1063', ['沙丘：第三部', '保羅亞崔迪特典海報', ['保羅亞崔迪特典 A3 海報']]],
  ['venice-1065', ['復仇者聯盟：末日崛起', '制霸款 A3 海報', ['制霸款 A3 海報']]],
  ['venice-1067', ['哥吉拉-0.0', '特殊工藝 A3 最終限定海報', ['王者基多拉｜特殊工藝 A3 最終限定海報']]],
  ['vieshow-4151', ['沙丘：第三部', '荃妮與 4DX 限定 A3 海報共 2 張', ['荃妮 A3 海報', '4DX 限定 A3 海報'],
    'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261221004.JPG', 430, 572, [256, 153, 123, 175], [256, 337, 123, 174]]],
  ['vieshow-4161-w6', ['哥吉拉-0.0', '哥吉拉特殊工藝 A3 海報', ['哥吉拉特殊工藝 A3 海報']]],
  ['vieshow-4161-w7', ['哥吉拉-0.0', '特殊工藝 A3 最終限定海報', ['王者基多拉｜特殊工藝 A3 最終限定海報']]],
  ['vieshow-4195', ['哥吉拉-0.0 黑白版', '黑白版特殊工藝 A3 海報', ['黑白版特殊工藝 A3 海報'],
    'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261209002.jpg', 1448, 1810, [224, 771, 348, 490]]],
  ['vieshow-4197', ['沙丘：第三部', '命運對峙橫幅特製海報', null,
    'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261204001.JPG', 430, 572, [45, 342, 340, 160]]],
  ['vieshow-4209', ['沙丘：第三部', 'IMAX 獨家 A3 海報組，含 2 張', ['IMAX 獨家 A3 海報（圖 1）', 'IMAX 獨家 A3 海報（圖 2）'],
    'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261221003.JPG', 430, 572, [90, 336, 122, 174], [218, 336, 122, 174]]],
  ['vieshow-4210', ['沙丘：第三部', '厄莉婭、荃妮與命運對峙 A3 海報共 3 張', ['厄莉婭 A3 海報', '命運對峙 A3 海報', '荃妮 A3 海報'],
    'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261221005.JPG', 430, 572, [27, 350, 120, 169], [155, 350, 119, 169], [283, 350, 120, 169]]],
  ['vieshow-4215', ['五月天 5525 大電影：昨日重現', '前導視覺 A3 海報', null,
    'https://www.unicornpopcorn.com.tw/ForVsWeb/upload/event/event_20261224004.jpg', 430, 572, [68, 321, 125, 177]]],
]);

load();
breeze(3600);
