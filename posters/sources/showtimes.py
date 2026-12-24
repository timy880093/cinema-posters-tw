"""秀泰影城的官方電影資訊與特別場票種"""

import re
from datetime import date

from bs4 import BeautifulSoup

from ..registry import SOURCES
from .programme import key, period, picture, result, week

SOURCE = SOURCES["showtimes"]
_LISTED_DAY = re.compile(r"(?:20\d\d/)?\d{1,2}/\d{1,2}\s*(?:[（(][一二三四五六日][)）])?")


def _field(lines, label):
    matches = [line.split("】", 1)[1].strip() for line in lines if line.startswith(f"【{label}】")]
    if len(matches) > 1:
        raise ValueError("同頁多組活動規則無法確定分館")
    return matches[0] if matches else ""


def _venue_dates(lines):
    raw = _field(lines, "活動日期")
    venues = _field(lines, "活動影城")
    headers = [i for i, line in enumerate(lines) if line.startswith("【活動日期") and not line.startswith("【活動日期】")]
    if not headers:
        return {v.strip(): raw for v in re.split(r"[、，,]", venues)}, False
    if len(headers) != 1 or raw or venues or not re.fullmatch(r"【活動日期\s*[/／]\s*影城】", lines[headers[0]]):
        raise ValueError("秀泰分館日期規則重疊或無法辨識")
    # 活動日期與分館逐列配對，即使場次表僅剩未開演的幾場也保留公告日期
    mapped = {}
    for line in lines[headers[0] + 1:]:
        if line.startswith("【活動內容】"):
            break
        days, separator, sites = line.removeprefix("🔺").replace("：", ":").partition(":")
        if not separator or not all(_LISTED_DAY.fullmatch(day.strip()) for day in days.split("、")):
            raise ValueError("秀泰分館日期格式不明")
        for site in re.split(r"[、，,]", sites):
            venue = site.strip()
            if not venue or re.search(r":|待定|待確認|另行公告", venue):
                raise ValueError("秀泰分館不明")
            # 同館可分列於不同日期，重複列出同一天則無法確定規則
            listed = [*mapped.get(venue, []), *(day.strip() for day in days.split("、"))]
            if len({re.sub(r"\s*[（(].*", "", day) for day in listed}) != len(listed):
                raise ValueError("秀泰分館日期重複")
            mapped[venue] = listed
    if not mapped:
        raise ValueError("秀泰分館日期空白")
    return {venue: "、".join(listed) for venue, listed in mapped.items()}, True


def _posters(content, formats, session):
    gifts = []
    restricted = None
    versions = {v.strip() for v in re.split(r"[、，,／/]", formats) if v.strip()}
    # 「凡購買」也常用於普通票，不能據此把單一版本的活動當成分版方案
    by_version = len(versions) > 1 or any(
        re.match(r"[（(]\d+[）)]\s*凡購買.{1,80}指定", line) for line in content
    )
    for line in content:
        if "海報" not in line or re.search(r"退票|毀損|不贈送?海報", line):
            continue
        if by_version:
            rule = re.fullmatch(r"[（(]\d+[）)]\s*凡購買(.{1,80}?)指定(\S+場)次[，,]\s*可兌換[：:]\s*(.+)", line)
            if not rule or rule[1].strip() not in versions or rule[2] != session or restricted:
                raise ValueError("秀泰海報與指定場次無法配對")
            restricted, line = rule[1].strip(), rule[3]
        for part in line.split("、"):
            if "海報" in part and re.search(r"\d+\s*張|贈送|特典", part) and "不贈" not in part:
                gifts.append(" ".join(part.split()).split("(贈品")[0].strip())
    return gifts, restricted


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
    lines = [line.strip() for text in summary.stripped_strings for line in text.splitlines() if line.strip()]
    body = summary.get_text()
    # 上映日期、售票日、退票時須退回海報等文字都不能證明特典存在
    start = next((i for i, line in enumerate(lines) if line.startswith("【活動內容】")), None)
    if start is None or "直播" in name:
        return []
    session = ""
    match = re.fullmatch(r"(.+?)\s+(\S+場)", name)
    if match:
        name, session = match.groups()
    offer = _field(lines, "活動內容")
    formats = _field(lines, "放映版本")
    stop = next((i for i in range(start + 1, len(lines)) if "注意事項" in lines[i]), len(lines))
    content = [offer, *lines[start + 1:stop]]
    gifts, restricted = _posters(content, formats, session)
    if not gifts:
        return []
    if any(line.startswith("【放映版本") and not line.startswith("【放映版本】") for line in lines):
        raise ValueError("秀泰複合放映版本無法辨識")
    meta = page.select_one(".seo-meta")
    release = re.search(r"上映日期[：:]\s*(20\d\d)-(\d\d)-", meta.get_text() if meta else "")
    image = page.select_one("img.seo-poster")
    limit = re.search(r"每人限購\s*\d+\s*張", body)
    desc = [offer] if offer else []
    if restricted:
        desc.append(f"限 {restricted} 指定場次兌換")
    pickup = [line.strip("※ ") for line in content if "特典領取期間" in line]
    if len(pickup) > 1:
        raise ValueError("秀泰有多組領取期間")
    desc.extend(pickup)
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
    locations, mapped = _venue_dates(lines)
    for venue, raw in locations.items():
        months = re.findall(r"(?<!\d)(\d{1,2})/\d{1,2}", raw)
        year = None
        if release and months and all(abs(int(release[2]) - int(m)) < 6 for m in months):
            year = int(release[1])
        span = period(raw, year)
        # 總場次表沒有分版證據，不能把其他版本的開演時間算進限定場
        times = _times(page, venue, span) if venue and not restricted else {}
        sessions = [session, restricted or formats, *times.values()]
        applicable = span
        # 多館多日只配對官網該館已列的場次，未列時不推定所有日期都適用
        if not mapped and len(locations) > 1 and span["start"] != span["end"]:
            days = sorted(times)
            applicable = (dict(start=days[0], end=days[-1], dates=days) if days
                          else dict(start=None, end=None, dates=[]))
        if raw and not applicable["start"]:
            sessions.append(f"公告日期 {raw}，適用日待確認")
        events.append(dict(
            id=f"showtimes-{ident}-{key(venue, restricted) if restricted else key(venue)}",
            movie=name, gift="、".join(gifts),
            week=week(title.get_text()), venues=[venue] if venue else [],
            sessions="，".join(filter(None, sessions)) or None, description="，".join(desc) or "領取方式依影城公告",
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
