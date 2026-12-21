"""光點華山的館內公告、館慶套票與明載海報場的時刻表"""

import re
from collections import defaultdict
from datetime import date, timedelta
from unicodedata import normalize
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..registry import SOURCES
from .programme import key, period, picture, result, week

SOURCE = SOURCES["spot"]
HOME = urljoin(SOURCE.url, "/")
MOVIES = HOME + "movie/nowplaying.html"
TIMES = HOME + "movie/schedule.html"
_ENDED = re.compile(r"(?:贈送|發放|兌換|售|贈|送|兌|領)(?:完畢|完|罄)(?!為止|為限|即止|止)"
                    r"|(?:停止|暫停|不再)(?:贈送|發放)")
_DENIED = re.compile(r"(?:不|未|非|無|勿|沒有)(?:予|會|再|提供)?(?:贈|送)")


def _name(title):
    return "".join(normalize("NFKC", title).split())


def _images(board, movies):
    images = {}
    for card in movies.select(".nowplayingdiv"):
        title = card.select_one(".nowplayingtext_title")
        img = card.select_one("img[src]")
        if title and img:
            images[_name(title.get_text())] = picture(SOURCE, MOVIES, img["src"], "movie")
    for heading in board.select(".col-12 h4"):
        title = re.match(r"【([^】]+)】", heading.get_text(strip=True))
        card = heading.find_parent("div", class_="col-12")
        img = card.select_one(".giftsimg2 img[src]")
        if title and img:
            ref = picture(SOURCE, SOURCE.url, img["src"], "announcement")
            if ref["image"]:
                images[_name(title[1])] = ref
    return images


def _screenings(page):
    tables = page.find_all("table", id=re.compile(r"^20\d{6}$"))
    if not tables:
        raise ValueError("光點場次表結構異常")
    films = defaultdict(list)
    for table in tables:
        day = date.fromisoformat(table["id"]).isoformat()
        for row in table.find_all("tr"):
            cells = row.find_all("td", recursive=False)
            if len(cells) < 2:
                continue
            hour = cells[0].get_text(strip=True)
            title = re.match(r"(.+?)\s*[（(]海報場[）)]", cells[1].get_text(" ", strip=True))
            if title and re.fullmatch(r"\d{1,2}:\d\d", hour):
                films[title[1]].append((day, hour))
    return films


def _event(movie, label, desc, session, url, span, *, number=None, art=None):
    return dict(
        id="spot-" + key(url, movie, session, str(number)), movie=movie, gift=label,
        sessions=session, description=desc, venues=[SOURCE.name], url=url, week=number,
        **span, **(art or {"image": None, "imageKind": None}),
    )


def _packages(section, url, year):
    # 套票章節以共用票價及贈品說明收尾，之後的抽獎、課程不能沿用相同規則
    text = section.get_text("\n", strip=True)
    details = text.split("特典套票組", 1)[1]
    info = re.search(r"放映時間[：:]([^\n]+)", details)
    price = re.search(r"售價[：:]\s*NT\s*(\d+)[^\n]*海報", details)
    if not info or not price:
        raise ValueError("光點特典套票內容異常")
    gifts = {}
    for part in info[1].split("｜"):
        entry = re.match(r"(.+?)(\d{1,2}[./].+)", part.strip())
        if entry:
            gifts[entry[1]] = entry[2]
    header = next((h for h in section.select("strong") if "特典套票組" in h.get_text()), None)
    if not header:
        raise ValueError("找不到光點套票章節")
    img = header.find_next_sibling("img", src=True, alt="海報")
    art = picture(SOURCE, url, img and img["src"], "gift")
    events = []
    for heading in header.find_next_siblings("strong"):
        title = heading.get_text(strip=True)
        film, _, edition = title.partition(" — ")
        if film not in gifts:
            break
        number = week(edition)
        item = re.split(r"[（(]", edition, maxsplit=1)[0]
        label = (item + " " if item else "") + "工藝特典海報"
        terms = f"特典套票 {price[1]} 元，含一般放映場次電影票與海報各 1 張"
        if "均無獨家典藏特典" in details:
            terms += "，一般票不含特典"
        if number:
            terms += f"，全片放映期為 {gifts[film]}，分週適用日依館方公告"
        span = period("" if number else gifts[film], year)
        events.append(_event(film, label, terms, "一般場次特典套票", url, span,
                             number=number, art=art))
    if not events:
        raise ValueError("光點套票片單未能對應")
    return events


def _paired_gifts(title, notes, days, bulletins, url, theme, art):
    # 館慶只寫兩款特典，必須能從同片、同場、同價的雙海報套票確認品項
    pair = re.search(r"單一票價NT\s*(\d+)[，,]\s*含([^，。]+兩款特典各乙張)", notes)
    if not pair or not days:
        return []
    overlapping = [e for e in bulletins if _name(e["movie"]) == _name(title)
                   and e["start"] in days and e["start"] == e["end"]]
    if not overlapping or not all(
        re.fullmatch(r"(?:A\d)?海報1組2張", e["gift"])
        and f"{pair[1]}元" in e["description"].split("，") for e in overlapping
    ):
        return []
    for item in overlapping:
        item["description"] += "，套票含" + pair[2]
    # 加場公告調整的票價及限換規則只適用該公告場次
    extras = {item["start"] for item in overlapping}
    return [_event(title, overlapping[0]["gift"], notes, f"{theme} {day}", url,
                   dict(start=day, end=day, dates=[]), art=art) for day in days if day not in extras]


def _anniversary(page, url, year, images, bulletins, excluded):
    sections = page.select(".hs_forum5")
    if not sections:
        raise ValueError("光點館慶頁結構異常")
    events = []
    for section in sections:
        header = section.find_previous(class_="hs_forum4")
        if not header or not re.search(r"海報|兩款特典", section.get_text()):
            continue
        if "特典套票組" in section.get_text():
            events.extend(_packages(section, url, year))
            continue
        theme = header.get_text(strip=True)
        img = section.select_one("img[src]")
        group_art = picture(SOURCE, url, img and img["src"], "movie")
        for heading in section.find_all("strong", recursive=False):
            # 每部片獨立取規則，不跨到下一個片名
            notes = []
            for node in heading.next_siblings:
                if node.name == "strong":
                    break
                if node.name is None:
                    notes.extend(line.strip() for line in node.splitlines())
            dates = next((n for n in notes if re.match(r"日期[：:]", n)), "")
            desc = "，".join(n.strip("※ 。") for n in notes
                            if (n.startswith("※") and re.search(r"贈|送|票價|特典|海報", n))
                            or (_ENDED.search(n) and re.search(r"票|贈品|海報|特典|^※", n)))
            if not desc:
                continue
            title = re.split(r"\s+(?=[A-Za-z])", heading.get_text(strip=True), maxsplit=1)[0]
            span = period(dates, year)
            parts = re.split(r"[，,。；;！!]|但", desc)
            gift = next((m[1] for part in parts if not _DENIED.search(part)
                         and (m := re.search(r"(?:贈送|有送|套票送|隨票送)(.*?海報)", part))), None)
            # 一般票的限制不能撤掉仍販售的特典套票
            if any(_ENDED.search(part) or (not gift and _DENIED.search(part))
                   for part in parts if "一般票" not in part):
                excluded[_name(title)].append(span)
                continue
            art = images.get(_name(title), group_art)
            if not gift:
                events.extend(_paired_gifts(title, desc, span["dates"], bulletins, url, theme, art))
                continue
            days = span["dates"] if "款式不同" in desc else []
            for day in days or [None]:
                session = theme
                if day:
                    span = dict(start=day, end=day, dates=[])
                    session += " " + day
                terms = desc.replace("。", "，")
                if art["imageKind"] == "announcement" and span["dates"]:
                    terms += "，日期依館慶專題頁，單張宣傳圖可能只列部分場次"
                events.append(_event(title, gift, terms, session, url, span, art=art))
    return events


def _bulletins(board, years, images):
    """加場公告將放映日與分批開賣日寫在同一行，只採放映日期"""
    events = []
    for heading in board.select(".col-12 h4"):
        title = heading.get_text(strip=True)
        movie = re.search(r"《([^》]+)》", title)
        if not movie:
            continue
        card = heading.find_parent("div", class_="col-12")
        lines = list(card.stripped_strings)
        offer = next((s for s in lines if "海報套票" in s and movie[0] in s), "")
        if not offer:
            continue
        film = movie[1]
        label = re.search(r"(?:A\d)?海報\d+組\d+張", offer)
        conditions = re.findall(r"\d+元|每人限換\d+套", offer)
        if "一般票價" in card.get_text() and "無特典" in card.get_text():
            conditions.append("一般票不含特典")
        desc = "，".join(["限購買海報套票", *conditions])
        year = int(next(iter(years))) if "館慶" in title and len(years) == 1 else None
        for line in lines:
            new_year = re.search(r"(20\d\d)年放映場次", line)
            if new_year:
                year = int(new_year[1])
            if not re.match(r"・\s*\d{1,2}/\d{1,2}", line):
                continue
            raw, _, presale = line.partition("放映場次")
            span = period(raw, year)
            if not span["start"]:
                raise ValueError("光點加場日期缺少年份")
            hour = re.search(r"\d{1,2}:\d{2}", raw)
            session = "預計加場 " + span["start"]
            if hour:
                session += " " + hour[0]
            info = desc
            if "開賣" in presale:
                info += "，" + presale.strip(" ，。")
            item = _event(film, label[0] if label else "套票海報", info, session,
                          SOURCE.url, span, art=images.get(_name(film)))
            if span["dates"]:
                item["sessions"] = "預計加場 " + "、".join(span["dates"])
            events.append(item)
    return events


def _blocked(exclusions, day):
    for span in exclusions:
        if span["dates"]:
            if day in span["dates"]:
                return True
        elif span["start"] and span["start"] <= day and (not span["end"] or day <= span["end"]):
            return True
    return False


def _available(events, excluded):
    # 公告可能先於停止發放通知出現，只移除同片受影響的放映日
    for event in events:
        exclusions = excluded.get(_name(event["movie"]))
        if not exclusions or not event["start"]:
            yield event
            continue
        days = event["dates"]
        if not days:
            first = date.fromisoformat(event["start"])
            last = date.fromisoformat(event["end"]) if event["end"] else first
            if (last - first).days >= 366:
                raise ValueError("光點活動拆分後超過日期清單上限")
            days = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
        remaining = [day for day in days if not _blocked(exclusions, day)]
        if not remaining:
            continue
        if remaining != days:
            event.update(start=remaining[0], end=remaining[-1], dates=remaining if len(remaining) > 1 else [])
            if event["url"] == SOURCE.url:
                event["sessions"] = "預計加場 " + "、".join(remaining)
        yield event


def _with_times(events, films, images, today, excluded):
    confirmed = defaultdict(set)
    for movie, slots in films.items():
        for day, hour in sorted(set(slots)):
            if _blocked(excluded.get(_name(movie), ()), day):
                continue
            options = [e for e in events if _name(e["movie"]) == _name(movie)
                       and (day in e["dates"] if e["dates"] else e["start"] and e["end"]
                            and e["start"] <= day <= e["end"])]
            if len(options) == 1:
                event = options[0]
                confirmed[event["id"]].add(day)
                if event["sessions"].endswith(day):
                    event["sessions"] += " " + hour
                elif f"{day} {hour}" not in event["sessions"]:
                    event["sessions"] += f"，{day[5:].replace('-', '/')} {hour}"
            elif not options:
                span = dict(start=day, end=day, dates=[])
                events.append(_event(movie, "海報場", "依場次表標示，票種與領取條件請向館方確認",
                                     f"海報場 {day} {hour}", TIMES, span, art=images.get(_name(movie))))

    for event in events:
        if not event["dates"]:
            continue
        missing = [day[5:].replace("-", "/") for day in event["dates"]
                   if day >= today.isoformat() and day not in confirmed[event["id"]]]
        if missing:
            # 館慶頁會先列日期，海報場時刻表逐週公布
            already_listed = event["url"] == SOURCE.url and not confirmed[event["id"]]
            label = "" if already_listed else "、".join(missing) + " "
            event["sessions"] += f"，{label}時間待確認"


def collect(fetch, today):
    board = BeautifulSoup(fetch(SOURCE.url), "html.parser")
    if not board.select_one(".newscon1 h4"):
        raise ValueError("光點館內活動頁結構異常")
    complete = True
    try:
        movies = BeautifulSoup(fetch(MOVIES), "html.parser")
        complete = bool(movies.select_one(".nowplayingdiv"))
    except RuntimeError:
        complete = False
        movies = BeautifulSoup("", "html.parser")
    images = _images(board, movies)
    links = list(board.select("a[href]"))
    try:
        home = BeautifulSoup(fetch(HOME), "html.parser")
        home_links = home.select("a[href]")
        complete &= bool(home_links)
        links.extend(home_links)
    except RuntimeError:
        complete = False
    years = set()
    for link in links:
        match = re.fullmatch(r"https?://www\.spot-hs\.org\.tw/anniversary/anniversary(20\d\d)\.html",
                             urljoin(HOME, link["href"]))
        if match:
            years.add(match[1])
    try:
        events = _bulletins(board, years, images)
    except ValueError:
        events, complete = [], False
    bulletins = events.copy()
    excluded = defaultdict(list)
    for year in sorted(years):
        url = HOME + f"anniversary/anniversary{year}.html"
        try:
            page = BeautifulSoup(fetch(url), "html.parser")
            events.extend(_anniversary(page, url, int(year), images, bulletins, excluded))
        except (ValueError, RuntimeError):
            complete = False
    try:
        films = _screenings(BeautifulSoup(fetch(TIMES), "html.parser"))
    except (ValueError, RuntimeError):
        films, complete = {}, False
    events = list(_available(events, excluded))
    _with_times(events, films, images, today, excluded)
    return result(events, complete)
