"""威秀列表、週次段落與場次分館對照"""

from collections import Counter
from hashlib import sha256
import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .offers import announcement, clean, collect_details, period, split_venues, week_number


INDEX = "https://www.vscinemas.com.tw/event/index.aspx"
DETAIL = "https://www.vscinemas.com.tw/event/detail.aspx?id="
WEEK_TITLE = re.compile(r"[【〖\[]\s*((?:首|第\s*[\d一二三四五六七八九十]{1,3}\s*)[週周])\s*[】〗\]]")
HALLS = re.compile(r"(IV(?: 4DX 3D| TITAN)?特別場)\s*:\s*([^✅🎬\n]+)")


def _locations(text):
    return list(dict.fromkeys(part.strip() for part in re.split("[、,]", text) if part.strip()))


def _index(fetch):
    ids = {}
    pages = [1]
    for number in pages:
        url = INDEX if number == 1 else f"{INDEX}?p={number}"
        page = BeautifulSoup(fetch(url), "html.parser")
        found = False
        for link in page.select("a[href]"):
            target = urljoin(INDEX, link["href"])
            if target.startswith(DETAIL) and re.fullmatch(r"\d{1,10}", key := target[len(DETAIL):]):
                ids[key] = target
                found = True
            if target.startswith(INDEX + "?p="):
                page_no = target.split("=")[-1]
                if re.fullmatch(r"[1-9]\d?", page_no) and int(page_no) not in pages:
                    pages.append(int(page_no))
        if not found:
            raise ValueError("威秀電影活動清單已變動")
    return ids


def _offers(content):
    sections = WEEK_TITLE.split(content)
    if len(sections) == 1:
        yield None, "", content
        return
    for label, section in zip(sections[1::2], sections[2::2]):
        # 同週可能另有 IMAX 贈品，放映區間及可領日期都與數位版不同
        offers = re.split(r"(?=凡購買\s*\d{1,2}/\d{1,2})", section)
        for offer in offers:
            if offer.strip() and "海報" in offer:
                yield week_number(label), label, offer


def _detail(html, url, key, today):
    page = BeautifulSoup(html, "html.parser")
    text = clean(page.get_text(" ", strip=True))
    if "活動辦法" not in text:
        raise ValueError("威秀公告未找到活動辦法")
    preface, content = re.split(r"活動辦法\s*:?", text, maxsplit=1)
    content = re.split(r"注意事項\s*:?|回上一頁", content)[0].strip()
    title = next((clean(h.get_text(strip=True)) for h in page.select("h1,h2") if "《" in h.get_text()), "")
    if "海報" not in content + title:
        return []
    if not title:
        raise ValueError("威秀海報公告缺少片名")
    poster = next((img.get("src") for img in page.select("img[alt][src]") if "《" in img["alt"]), None)
    if not poster and (meta := page.select_one('meta[property="og:image"][content]')):
        poster = meta["content"]
    location = re.search(r"活動地點\s*:?\s*(.*)", preface)
    venues = _locations(location[1]) if location else []
    outer = re.search(r"開始日期\s*:?\s*([\d/]+)\s*截止日期\s*:?\s*([\d/]+)", preface)
    outer_start, outer_end = None, None
    if outer:
        outer_start, outer_end = (date.fromisoformat(s.replace("/", "-")) for s in outer.groups())
    groups = list(_offers(content))
    occurrences = Counter((number, "IMAX" in part) for number, _, part in groups)
    items = []
    for number, week, section in groups:
        imax = "IMAX" in section
        event_id = "vieshow-" + key + (f"-w{number}" if number else "")
        if number and imax:
            event_id += "-imax"
        event = announcement(event_id, url, f"{title} {week}", section, outer_start or today, poster, venues)
        if not event:
            continue
        if number and imax and any("IMAX" not in part for _, _, part in groups):
            event["venues"] = []
        if opening := re.search(r"(\d{1,2}/\d{1,2})(?:\([一二三四五六日]\))?\s*開放領取", section):
            if opening[0] not in event["description"]:
                event["description"] += f"，{opening[1]} 開放領取"
        if occurrences[number, imax] > 1:
            version = "|".join(event[field] or "" for field in ("sessions", "gift", "start", "end"))
            event_id += "-" + sha256(version.encode()).hexdigest()[:12]
            event["id"] = event_id
        if number and outer_end and event["end"] and event["end"] > outer_end.isoformat():
            event["description"] += f"，公告表頭至 {outer_end:%m/%d}，單週適用日不同，請先向影城確認"
        if not number and outer_start:
            if "活動日期" in section or "放映日期" in section:
                days = re.split(r"(?=活動日期|放映日期)", section, maxsplit=1)[-1]
                event["start"], event["end"], event["dates"] = period(days, outer_start)
            elif "二刷" in title:
                # 資格取得日和實際兌換日不能混用
                event["start"], event["end"], event["dates"] = period(
                    section.split("兌換方式")[-1], outer_end
                )
                event["description"] = f"需先符合會員二刷資格，詳見官網，{event['description']}"
            if event["start"] is None:
                event["start"] = outer_start.isoformat()
                event["end"] = outer_end.isoformat()
            elif event["end"] is None and "二刷" in title:
                event["end"] = outer_end.isoformat()
            if pickup := re.search(r"特典兌換期間\s*:?\s*(20\d\d/\d{1,2}/\d{1,2})\s*[-~至]\s*"
                                    r"(20\d\d/\d{1,2}/\d{1,2})", section):
                event["description"] += f"，特典兌換期間 {pickup[1]} 至 {pickup[2]}"
        halls = HALLS.findall(section)
        if halls:
            for label, places in halls:
                suffix = {"IV 4DX 3D特別場": "iv-4dx", "IV TITAN特別場": "iv-titan",
                          "IV特別場": "iv"}[label]
                items.append({
                    **event, "id": f"{event_id}-{suffix}", "sessions": label,
                    "venues": _locations(places.split("單人套票")[0]),
                })
        else:
            items.extend(split_venues(event, section, outer_start or today))
    return items


def collect(fetch, today):
    urls = _index(fetch)
    return collect_details(urls, lambda key: _detail(fetch(urls[key]), urls[key], key, today))
