"""將官方活動中的片名、贈品及適用日期轉成短欄位"""

from hashlib import sha256
import re
import unicodedata
from datetime import date, timedelta
from urllib.parse import urljoin, urlsplit


DAY = r"(?:(20\d\d)[年/-])?(\d{1,2})[月/-](\d{1,2})(?:日)?(?:\s*\([一二三四五六日天]\))?"
DATE = re.compile(rf"(?<!\d){DAY}(?!\d)")
EXPLICIT = re.compile(r"(?:活動日期|適用場次|放映日期|活動日|放映日|場次日期|限定?於?)\s*[:|]?\s*(?=\d{1,4}[年/月-])")
THROUGH = re.compile(r"\s*(?:到|至|[~～\-—–－])\s*")
JOIN = re.compile(r"\s*[、,]\s*(?=\d{1,4}[年/月-])")
BOOTH = re.compile(rf"(?<!\d){DAY}\s*([^、,。:\d]{{1,30}}?(?:館|影城|戲院|中心|影廳))\s*((?:[01]?\d|2[0-3]):[0-5]\d)")
WEEK = re.compile(r"(?:首|第\s*([一二三四五六七八九十\d]{1,3})\s*)[周週]")
NO_GIFT = re.compile(r"(?:不(?:再|另|會)?(?:贈送?|送|提供|含)|未贈|無)[^,。]{0,12}海報|"
                     r"海報(?:展示|設計|比賽|展覽)|(?:海報|贈品).{0,8}(?:已贈完|已送完|已兌換完畢|已售罄)")
BONUS = re.compile(r"領取|兌換|加購|套票|套餐|贈送?|特典|購票禮|隨票|即(?:可)?(?:獲得|得)|隨票送|買.{0,12}送|入場禮")
DESIGN = re.compile(r"(?:([AB]\d)\s*)?[「【〖]([^「」【】〖〗]{1,30}[款版])[」】〗]\s*"
                    r"((?:[AB]\d\s*)?(?:限定|工藝|特殊印刷|特典)?海報)(?!袋|收納|保護)", re.I)
FORMATS = re.compile(r"INFINITY VISION|IMAX(?:\s*(?:2D|3D))?|4DX(?:\s*3D)?|TITAN(?: SCREEN)?|"
                     r"Dolby Cinema|(?:數位\s*)?[23]D|特別場|指定場次|任一版本|不限場次|首映場", re.I)


def clean(value):
    value = unicodedata.normalize("NFKC", value)
    return " ".join(value.replace("\u200b", "").split())


def week_number(title):
    found = WEEK.search(clean(title))
    if not found:
        return None
    raw = found[1] or "一"
    if raw.isdecimal():
        return int(raw) or None
    numerals = "〇一二三四五六七八九"
    if "十" in raw:
        high, low = raw.split("十", 1)
        if len(high) <= 1 and len(low) <= 1 and high in numerals and low in numerals:
            return numerals.index(high or "一") * 10 + numerals.index(low or "〇")
    return numerals.index(raw) if len(raw) == 1 and raw in numerals else None


def _day(parts, anchor):
    year, month, day = (int(p) if p else None for p in parts)
    # 無年份時僅處理靠近公告日的跨年，不能讓逆序區間自動變成一年
    if year is None:
        year = anchor.year
        if anchor.month >= 11 and month <= 2:
            year += 1
        elif anchor.month <= 2 and month >= 11:
            year -= 1
    return date(year, month, day)


def period(text, anchor):
    text = clean(text)
    label = EXPLICIT.search(text)
    if label:
        first = DATE.match(text, label.end())
    else:
        first = next((m for m in DATE.finditer(text) if not re.search(
            r"售票|開賣|預售|開放|發佈|發布|兌換期|領取", text[max(0, m.start() - 12):m.start()]
        )), None)
    if not first:
        return None, None, []
    start = _day(first.groups(), anchor)
    after = text[first.end():].lstrip()
    if after.startswith("起") and not after.startswith(("起預售", "起開賣", "起售票")):
        return start.isoformat(), None, []
    if not label and not (THROUGH.match(after) or JOIN.match(after) or
                          re.match(r"(?:\d{1,2}:\d{2})?\s*(?:場次|特別場|限定)", after)):
        return None, None, []

    # 可以混合單日及範圍，遇到省略月份的殘段則交給人工核對
    spans = []
    current = first
    while current:
        begin = _day(current.groups(), anchor)
        end = begin
        pos = current.end()
        if dash := THROUGH.match(text, pos):
            other = DATE.match(text, dash.end())
            if not other:
                return None, None, []
            end = _day(other.groups(), begin)
            if end < begin:
                raise ValueError("活動日期逆序")
            pos = other.end()
        spans.append((begin, end))
        if len(spans) > 366:
            raise ValueError("適用日過多")
        join = JOIN.match(text, pos)
        if not join:
            if re.match(r"\s*[、,]\s*\d{1,2}(?:日|[、,]|$)", text[pos:]):
                return None, None, []
            break
        current = DATE.match(text, join.end())
        anchor = end

    if len(spans) == 1:
        return spans[0][0].isoformat(), spans[0][1].isoformat(), []
    if sum((b - a).days + 1 for a, b in spans) > 366:
        raise ValueError("適用日過多")
    dates = sorted({(a + timedelta(days=n)).isoformat()
                    for a, b in spans for n in range((b - a).days + 1)})
    return dates[0], dates[-1], dates


def split_venues(event, text, anchor):
    if not event:
        return []
    text = clean(text)
    pairs = list(BOOTH.finditer(text))
    if not pairs:
        return [event]
    description = BOOTH.sub("", event["description"]).strip(" 、:,，")
    items = []
    for pair in pairs:
        when = _day(pair.groups()[:3], anchor).isoformat()
        venue, time = pair[4].strip(), pair[5]
        suffix = sha256(f"{venue}|{when}|{time}".encode()).hexdigest()[:12]
        items.append({
            **event, "id": event["id"] + "-" + suffix, "venues": [venue], "dates": [],
            "start": when, "end": when, "sessions": "，".join(filter(None, [event["sessions"], time])),
            "description": description or "詳見影城公告",
        })
    return items


def movie_title(text):
    for match in re.finditer(r"《([^《》]{1,160})》|【([^【】]{1,160})】|〖([^〖〗]{1,160})〗", text):
        name = next(part for part in match.groups() if part).strip()
        if not re.search(r"活動辦法|兌換方式|注意事項|海報|影城公告|最新消息|獨家|特典|第.{1,3}週|首週", name):
            return name
    return None


def image_url(page, raw):
    if not raw:
        return None
    url = urljoin(page, raw.strip())
    netloc = urlsplit(url).netloc
    if urlsplit(url).scheme != "https" or netloc not in {
        urlsplit(page).netloc, "www.unicornpopcorn.com.tw", "skcit.skcinemas.com",
    }:
        return None
    return url


def announcement(key, page, title, body, anchor, image=None, venues=None):
    title, body = clean(title), clean(body)
    text = f"{title} {body}"
    if "海報" not in text or "得獎名單" in title or NO_GIFT.search(text):
        return None
    clauses = [part for field in (title, body) for part in re.split(r"[。,，!！;；]", field)]
    if not any("海報" in part and BONUS.search(part) for part in clauses):
        return None
    if re.search(r"抽(?:出|獎|中).{0,12}海報", text):
        return None
    movie = movie_title(title) or movie_title(body)
    if not movie:
        raise ValueError("有海報贈品但無法辨識片名")
    start, end, dates = period(body or title, anchor)
    if not start and title:
        start, end, dates = period(title, anchor)
    formats = list(dict.fromkeys(FORMATS.findall(text)))
    if start and (screening := re.search(r"(\d{1,2}:\d{2})\s*(?:場次|放映|特別場)", text)):
        formats.append(screening[1])
    named_gifts = re.findall(r"[「【〖]([^「」【】〖〗]{0,60}海報[^「」【】〖〗]{0,24})[」】〗]", text)
    if not named_gifts:
        # 有些公告只將款名括起來，尺寸與海報二字寫在引號外
        for part in clauses:
            if BONUS.search(part):
                for size, name, poster in DESIGN.findall(part):
                    if name != movie:
                        named_gifts.append(f"{size} {name} {poster}".strip())
    gift = "、".join(dict.fromkeys(named_gifts)) if named_gifts else (
        "A3 海報" if re.search(r"A3.{0,16}海報|海報.{0,6}A3", text, re.I) else "電影海報"
    )
    details = []
    for sentence in re.split(r"[。！!]", body):
        if re.search(r"票根|限購|限兌|每人|購買|購票|套票|加購|海報|兌換券", sentence):
            details.append(sentence.strip(" ：:，,、"))
    summary = "，".join(dict.fromkeys(details)).strip(" ，,")
    if len(summary) > 172:
        summary = summary[:164].rstrip(" ，,") + "…詳見官網"
    safe_image = image_url(page, image)
    return {
        "id": key, "movie": movie, "gift": gift, "week": week_number(title) or week_number(body),
        "start": start, "end": end, "dates": dates, "venues": venues or [],
        "sessions": "、".join(formats) or None, "description": summary or f"{title}，領取方式請見影城公告",
        "url": page, "image": safe_image, "imageKind": "announcement" if safe_image else None,
    }


def collect_details(items, read):
    """一筆明細失敗時保留其餘已確認的活動，交由上層合併前版"""
    events = []
    complete = True
    for item in items:
        try:
            events.extend(read(item))
        except (ValueError, RuntimeError):
            complete = False
    if not events and not complete:
        raise ValueError("活動詳情不完整，無法判斷是否有海報")
    return events, complete
