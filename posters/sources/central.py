"""斗六與嘉義的活動快訊，公告日、適用場次及開放領取日各自判讀"""

from datetime import date, timedelta
import re
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..validation import require
from .offers import NO_GIFT, clean, collect_details, period, week_number
from .programme import picture, result


DETAIL = re.compile(r"/?shownews\.aspx\?getId=[A-F0-9]{16}&getId1=([A-F0-9]{16})")
IMAGE = re.compile(r"/?upload/news/S_[a-z0-9_-]{1,64}\.(?:jpg|jpeg|png|webp)", re.I)
DETAIL_IMAGE = re.compile(r"https?://([^/]+)(/upload/other/[\u4e00-\u9fffA-Za-z0-9 _()-]{1,120}\.(?i:jpg|jpeg|png|webp))")
DAY = r"(?:20\d\d/)?\d{1,2}[/月]\d{1,2}日?(?:\s*\([一二三四五六日]\))?"
SPAN = re.compile(rf"(?<!\d){DAY}(?:\s*[-~至到、—–]\s*{DAY})*(?:\s*起)?")
POSTER = re.compile(r"[「【]([^「」【】]{0,75}海報[^「」【】]{0,24})[】」]")
STYLE = re.compile(r"[「【《]#?([^「」【】《》]{1,28})[」】》]\s*((?:A3\s*)?(?:特殊印刷|環球獨家特典|特典)?海報)")


def _text(node, selector):
    field = node.select_one(selector)
    value = field and clean(field.get_text(" ", strip=True))
    require(value, "活動頁缺少標題、日期或內容")
    return value


def _listing(fetch, source, today):
    url = source.url
    entries = {}
    seen = set()
    for number in (1, 2):
        try:
            page = BeautifulSoup(fetch(url), "html.parser")
            rows = page.select(".news_area > li")
            require(0 < len(rows) <= 32, "活動列表異常")
            before = len(seen)
            for row in rows:
                link = row.select_one("a[href]")
                match = link and DETAIL.fullmatch(link["href"])
                require(match, "活動明細網址異常")
                published = date.fromisoformat(_text(row, ".community_area").replace(".", "-"))
                key = match[1].lower()
                seen.add(key)
                if not today - timedelta(days=30) <= published <= today:
                    continue
                img = row.select_one(".n_pic img[src]")
                src = img["src"] if img and IMAGE.fullmatch(img["src"]) else None
                record = (urljoin(source.url, link["href"]), _text(row, ".n_title"), published, src)
                require(entries.setdefault(key, record) == record, "重複公告資料不一致")
            require(len(seen) > before, "活動列表頁面重複")
            next_page = page.select_one('.pagination a[title="第2頁"]')
            if number == 2 or not next_page:
                break
            href = next_page.get("href", "")
            require(re.fullmatch(r"/?news\.aspx\?getId=[A-F0-9]{16}&page=2", href), "分頁網址異常")
            url = urljoin(source.url, href)
        except (RuntimeError, ValueError):
            if number == 1:
                raise
            return entries, False
    return entries, True


def _dates(title, body, published, product, followup):
    applicable = None
    pickup = deadline = None
    for found in SPAN.finditer(body + " " + title):
        raw = found[0]
        before = found.string[max(found.start() - 10, 0):found.start()]
        after = found.string[found.end():found.end() + 18]
        stamp = re.sub(r"\([一二三四五六日]\)", "", raw).strip()
        if re.search(r"(?:兌換期間|領取期間|開放領取|領取日期)[:| ]*$", before) or re.match(
            r"\s*(?:開放兌換|至原購票影城|營業時間起開放兌換|起至所載期限)", after
        ):
            if not pickup:
                hour = re.match(r"[\s,]*(?:上午|早上)?\s*(\d{1,2}:\d\d)", after)
                pickup = stamp + (" " + hour[1] if hour else "")
                if "期間" in before:
                    deadline = period("活動日期:" + raw, published)[1]
            continue
        if product or followup or applicable:
            continue
        if re.search(r"(?:開賣|售票|預售)(?:時間|日期|期間)?[:| ]*$", before) or re.match(
            r"\s*(?:開放)?(?:售票|預售|開賣|兌換|領取|開送)", after
        ):
            continue
        if (re.search(r"起|[-~至到、—–]", raw) or re.search(r"活動日期[:| ]*$", before)
                or re.match(r"\s*[^，,。]{0,12}特別場", after)):
            applicable = raw
    return (period("活動日期:" + applicable, published) if applicable else (None, deadline, [])), pickup


def _movie(title, body, product):
    movie = re.search(r"《#?([^《》]{1,120})》", title) or re.search(r"《#?([^《》]{1,120})》", body)
    if product and not movie:
        movie = re.search(r"【(\S+)\s+[^】]+套組】", title)
    require(movie, "海報活動缺少片名")
    return movie[1].strip().replace(":", "：")


def _gift(offer, special):
    named = POSTER.search(offer)
    style = STYLE.search(offer)
    if special and style and re.search(r"(?:當週|隨週|第.{1,3}週)特典?海報|當週海報", offer):
        return f"{style[1]} {style[2]}及當週特典海報各 1 張"
    if named:
        name = named[1].strip().removesuffix("兌換券").removeprefix("黑白版限定特典").strip()
    elif style:
        name = f"{style[1].strip()} {style[2]}"
    elif match := re.search(r"兌換(?:限量)?([^。,]{1,18}海報)", offer):
        name = match[1].strip()
    else:
        name = "電影海報"
    if "A3" in offer and "A3" not in name:
        name = "A3 " + name
    return name.replace("|", "｜").replace(":", "：")


def _sessions(text, special, product):
    if product:
        return "商品加購限定，非一般場購票禮"
    if special:
        time = re.search(r"場次時間[|:]\s*(?:上午|早上)?\s*(\d{1,2}:\d{2})", text)
        return "特別場套票" + ("，" + time[1] if time else "")
    if "黑白版" in text:
        return "黑白版一般場" if "黑白版一般場" in text else "黑白版限定"
    if re.search(r"2D\s*一般場", text):
        return "2D 一般場"
    if formats := re.search(r"本贈品限([^,。]{1,90})電影票兌換", text):
        return "限 " + formats[1].replace("版/", "、").removesuffix("版")
    if "任一版本電影票" in text or "不限版本皆可兌換" in text:
        return "不限版本"
    if "任一場次" in text:
        return "任一場次"
    if re.search(r"特別場[^。]{0,25}不適用", text):
        return "特別場不適用"
    return None


def _summary(title, body, special, product, pickup):
    notes = []
    if product:
        name = re.search(r"【\S+\s+([^\s】]+)\s+[^】]*套組】", title)
        item = name[1] if name else ""
        notes.append(f"直購 {product[1]} 元{item}套組附贈海報，購買資格請見官網")
        if sale := re.search(r"(\d{1,2}月\d{1,2})日?營業時間起(?:準時)?開賣", body):
            notes.append(f"{sale[1]}日營業起販售")
    elif special:
        price = re.search(r"NT\$(\d+)", body)
        notes.append(f"套票每套 {price[1]} 元" if price else "須購買特別場套票")
        if "當天" in body and "現場購票" in body:
            notes.append("限當天現場購票")
        if "每人限購兩組" in body:
            notes.append("每人限購 2 組")
    elif re.search(r"(?:海報|特典|已領取)兌換券", body):
        if bought := re.search(r"(\d{1,2}/\d{1,2})(?:\([一二三四五六日]\))?\s*起購買", body):
            notes.append(f"{bought[1]} 起購票且已領券者適用")
        notes.append("持券至原購票影城領取" if "原購票影城" in body else "須先取得兌換券")
        if "券面" in body:
            notes.append("依券面期限辦理")
        if "開放兌換2週內" in body:
            notes.append("限開放兌換後 2 週內")
    elif re.search(r"每\s*[2兩二]\s*張票|電影票\s*[2兩二]\s*張", body):
        notes.append("每 2 張符合資格電影票換 1 份")
        if "合併" in body and "預購票" in body:
            notes.append("同館預購票可合併計算")
    else:
        if re.search(r"每張電影票可兌換\s*2\s*份", body):
            notes.append("每張電影票可兌換 2 份")
            if re.search(r"海報[^，,。]{0,8}[1一乙]\s*[張份]", body):
                notes.append("另有 1 份的註記，數量請先向影城確認")
        elif re.search(r"1\s*組\s*2\s*款", body):
            notes.append("符合資格的電影票可兌換 1 組 2 款")
        elif re.search(r"電影票\s*[1一乙]\s*張|每張電影票|一張票限", body):
            notes.append("憑 1 張符合資格的電影票領取")
        else:
            notes.append("依公告購買指定電影票")
    if "隨機" in body:
        count = re.search(r"共(?:有)?\s*(\d+)\s*款", body)
        notes.append((count[1] + " 款" if count else "") + "隨機發放")
    if limit := re.search(r"(?:每人|一個人)[^。]{0,8}限兌換?\s*[4四]\s*([張份])", body):
        notes.append("每人限兌 4 " + limit[1])
    if pickup:
        notes.append(f"領取時間 {pickup}")
    if "原購票影城" in body and not any("原購票影城" in part for part in notes):
        notes.append("至原購票影城兌換")
    return "，".join(notes)


def _detail_image(box, source, product):
    paths = []
    for img in box.select(".text_editor img[src]"):
        match = DETAIL_IMAGE.fullmatch(img["src"])
        if match and match[1] == source.host:
            paths.append(match[2])
    # 商品套組第二張是贈品公告，站外表情圖不計入張數
    if len(paths) == 1 or (product and len(paths) == 2):
        return f"https://{source.host}" + quote(paths[-1], safe="/()")
    return None


def _detail(fetch, source, venue, entry):
    key, (url, title, published, src) = entry
    page = BeautifulSoup(fetch(url), "html.parser")
    box = page.select_one(".show_box")
    require(box and _text(box, ".show_title") == title and
            _text(box, ".show_date") == published.strftime("%Y.%m.%d"), "活動明細與列表不符")
    body = _text(box, ".text_editor")
    require(len(body) <= 12000, "公告超長")
    offer = re.split("注意事項|快速傳送門|商品退換貨說明", body, maxsplit=1)[0]
    text = title + " " + body
    if (NO_GIFT.search(text) or re.search(r"已(?:全數|全部)?(?:送完|贈完|兌換完畢|兌完|售罄|發完|發送完畢)", text)
            or re.search(r"抽獎|抽出|得獎名單", title + offer)):
        return []
    followup = "兌換公告" in title and "兌換券" in body and "海報" in offer
    if not followup and not re.search(
        r"(?:贈|兌換|領取|領到|獲得|附送|隨票)[^,。]{0,84}海報(?!收納|袋|保護|僅供|展示)", offer
    ):
        return []
    product = re.search(r"直購價\s*\$(\d+)", offer)
    special = "特別場" in title and "套票" in offer
    if special:
        sites = re.findall(r"活動影城\s*[:|]\s*([^\s|,。]{1,30}影城)", offer)
        require(len(sites) <= 1, "特別場同時列出多館，時間待核對")
        if sites and sites[0] not in venue:
            return []
    (start, end, dates), pickup = _dates(title, offer, published, product, followup)
    movie = _movie(title, body, product)
    event = {
        "id": f"{source.id}-{key}", "movie": movie, "gift": _gift(offer, special),
        "week": week_number(re.sub(r"[週周]年", "年", title + (" " + offer if special else ""))),
        "start": start, "end": end, "dates": dates, "venues": [venue],
        "sessions": _sessions(text, special, product),
        "description": _summary(title, body, special, product, pickup), "url": url,
        **picture(source, url, _detail_image(box, source, product) or src, "announcement"),
    }
    return [(published, title, event, followup, "海報兌換券" in body)]


def collect_news(fetch, today, source, venue):
    entries, complete = _listing(fetch, source, today)
    records, details_ok = collect_details(entries.items(), lambda entry: _detail(fetch, source, venue, entry))
    complete = complete and details_ok
    activities = {}
    vouchers = {}
    for _, title, event, followup, voucher in sorted(records, key=lambda row: row[0]):
        special = "特別場套票" in (event["sessions"] or "")
        # 有些特別場與兌換券由多則公告拼成，未讀全時保留前版，避免舊公告覆蓋補充內容
        if not complete and (special or voucher or followup):
            continue
        key = event["id"]
        if followup or voucher:
            # 只合併能唯一對應的後續領取公告，保留原始電影票的適用場次
            reference = (event["movie"], event["gift"], "黑白版" in (event["sessions"] or ""))
            if not followup:
                vouchers.setdefault(reference, []).append(key)
            elif reference in vouchers:
                require(len(vouchers[reference]) == 1, "兌換公告對應多個領券活動")
                key = vouchers[reference][0]
                for field in ("id", "start", "end", "dates", "sessions", "week"):
                    event[field] = activities[key][field]
        elif special:
            # 先公告場次日期、再另發補上時間時，以較新的公告為準
            group = (title.rstrip("!"), tuple(event["dates"]), event["start"], event["end"], event["gift"])
            key = (group, event["sessions"])
            if event["sessions"] != "特別場套票":
                activities.pop((group, "特別場套票"), None)
        activities[key] = event
    return result(list(activities.values()), complete)
