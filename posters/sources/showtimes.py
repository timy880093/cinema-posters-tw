"""秀泰影城的官方電影資訊與特別場票種"""

import re
from datetime import date

from bs4 import BeautifulSoup

from ..registry import SOURCES
from .programme import key, period, picture, result, week

SOURCE = SOURCES["showtimes"]


def _field(lines, label):
    matches = [line.split("】", 1)[1].strip() for line in lines if line.startswith(f"【{label}】")]
    if len(matches) > 1:
        raise ValueError("同頁多組活動規則無法確定分館")
    return matches[0] if matches else ""


def _times(soup, venue, span):
    times = {}
    for grid in soup.select(".seo-card .seo-showtime-grid"):
        cinema = grid.find_previous_sibling("h3")
        day = grid.find_previous_sibling("p")
        if not cinema or not day or venue not in cinema.get_text(strip=True):
            continue
        md = re.search(r"(\d{1,2})月(\d{1,2})日", day.get_text())
        if not md or not span["start"] or not span["end"]:
            continue
        stamp = f"{int(md[1]):02d}-{int(md[2]):02d}"
        for year in {span["start"][:4], span["end"][:4]}:
            actual = date.fromisoformat(f"{year}-{stamp}").isoformat()
            if not (span["start"] <= actual <= span["end"]):
                continue
            if span["dates"] and actual not in span["dates"]:
                continue
            hours = [el.get_text(strip=True) for el in grid.select(".t")]
            if hours:
                times[actual] = f"{stamp.replace('-', '/')} {'、'.join(hours)}"
    return times


def _parse(html, ident, url):
    page = BeautifulSoup(html, "html.parser")
    title = page.select_one(".seo-hero h1")
    summary = next((h.find_next_sibling("div") for h in page.select(".seo-card h2")
                    if h.get_text(strip=True) == "劇情簡介"), None)
    if not title or not summary:
        raise ValueError("秀泰片介格式改變")
    name = title.get_text(strip=True)
    lines = list(summary.stripped_strings)
    body = summary.get_text()
    # 上映日期、售票日、退票時須退回海報等文字都不能證明特典存在
    offer = _field(lines, "活動內容")
    if not offer or "直播" in name:
        return []
    gifts = []
    offer_start = next(i for i, line in enumerate(lines) if line.startswith("【活動內容】"))
    for line in lines[offer_start:]:
        if "注意事項" in line:
            break
        for part in line.split("、"):
            if "海報" in part and re.search(r"\d+\s*張|贈送|特典", part) and not re.search(r"退票|毀損|不贈", part):
                gifts.append(" ".join(part.split()).split("(贈品")[0].strip())
    if not gifts:
        return []
    session = ""
    match = re.fullmatch(r"(.+?)\s+(\S+場)", name)
    if match:
        name, session = match.groups()
    meta = page.select_one(".seo-meta")
    release = re.search(r"上映日期[：:]\s*(20\d\d)-(\d\d)-", meta.get_text() if meta else "")
    raw = _field(lines, "活動日期")
    month = re.search(r"(\d{1,2})/", raw)
    year = int(release[1]) if release and month and abs(int(release[2]) - int(month[1])) < 6 else None
    span = period(raw, year)
    image = page.select_one("img.seo-poster")
    venues = _field(lines, "活動影城")
    limit = re.search(r"每人限購\s*\d+\s*張", body)
    desc = [offer]
    sale = _field(lines, "售票時間")
    if sale:
        desc.append("開賣 " + sale)
    if limit:
        desc.append(limit[0])
    if re.search(r"入場時\W*發放", body):
        desc.append("贈品於入場時發放")
    if "不適用於預售、購票禮" in body:
        desc.append("不與預售或其他購票禮併用")
    events = []
    locations = list(dict.fromkeys(v.strip() for v in re.split(r"[、，,]", venues)))
    for venue in locations:
        times = _times(page, venue, span) if venue else {}
        sessions = [session, _field(lines, "放映版本"), *times.values()]
        applicable = span
        # 多館多日只配對官網該館已列的場次，未列時不推定所有日期都適用
        if len(locations) > 1 and span["start"] != span["end"]:
            days = sorted(times)
            applicable = (dict(start=days[0], end=days[-1], dates=days) if days
                          else dict(start=None, end=None, dates=[]))
        if raw and not applicable["start"]:
            sessions.append(f"公告日期 {raw}，適用日待確認")
        events.append(dict(
            id=f"showtimes-{ident}-{key(venue)}", movie=name, gift="、".join(gifts),
            week=week(title.get_text()), venues=[venue] if venue else [],
            sessions="，".join(filter(None, sessions)) or None, description="，".join(desc),
            url=url, **applicable, **picture(SOURCE, url, image and image.get("src"), "movie"),
        ))
    return events


def collect(fetch, today):
    page = BeautifulSoup(fetch(SOURCE.url), "html.parser")
    links = page.select(".seo-movie-list li a[href]")
    if not links:
        raise ValueError("缺少秀泰節目列表")
    events, complete = [], True
    paths = dict.fromkeys(link["href"] for link in links)
    for path in paths:
        match = re.fullmatch(r"/programs/([0-9]{1,10})/", path)
        if not match:
            complete = False
            continue
        url = SOURCE.url + match[1] + "/"
        try:
            events.extend(_parse(fetch(url), match[1], url))
        except (RuntimeError, ValueError):
            complete = False
    return result(events, complete)
