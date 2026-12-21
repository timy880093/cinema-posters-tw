"""in89 官網選館清單與各館「活動公告」、「影城公告」公開資料"""

import json
import re

from bs4 import BeautifulSoup

from ..registry import SOURCES
from .programme import period, picture, result, week

SOURCE = SOURCES["in89"]


def _event(row, theater, venue, section):
    ident = row["new_id"]
    if row["theater_group_id"] != theater or not re.fullmatch(r"[0-9]+", ident):
        raise ValueError("in89 公告識別或分館不符")
    title = row["new_title"]
    lines = [title, *BeautifulSoup(row["new_detail"], "html.parser").stripped_strings]
    lines = [" ".join(line.split()).strip("。") for line in lines]
    if any(re.search(r"(?:海報|贈品)已(?:送完|兌完|贈完|兌換完畢)", line) for line in lines):
        return None
    gift = next((line for line in lines
                 if "海報" in line and re.search(r"贈|送|特典|兌換|套票|加購", line)
                 and not re.search(r"退票|瑕疵|不贈|不送|未贈|無海報|已送完|已兌完", line)), None)
    if not gift:
        return None
    movie = re.search(r"《([^》]+)》", " ".join(lines))
    if not movie:
        raise ValueError("in89 海報活動未能分辨電影")
    raw = next((line for line in lines if re.search(r"活動(?:日期|時間|期間)|適用日期", line)), "")
    year = int(row["new_start"][:4]) if row.get("new_start") else None
    sessions = next((s for s in lines if re.search(r"場次|特別場|限定廳", s)), None)
    details = [s for s in lines[1:] if re.search(r"購票|領取|兌換|限購|限領|票價|套票", s)]
    url = f"{SOURCE.url}news_detail.aspx?TheaterId={theater}&type={section}&id={ident}"
    return dict(
        id=f"in89-{theater}-{ident}", movie=movie[1], week=week(title), venues=[venue],
        gift=gift, sessions=sessions, description="，".join(details[:3]) or gift, url=url,
        **period(raw, year), **picture(SOURCE, url, row.get("new_photo"), "announcement"),
    )


def _read(body, theater, venue, section):
    data = json.loads(body)
    if data.get("errorcode") == "1" and data.get("desc") == "查無資料":
        return [], True
    if data.get("errorcode") != "0":
        raise ValueError("in89 公告無法使用")
    detail = data["detail"]
    if not isinstance(detail["rows"], list) or detail["nowpage"] != 1:
        raise ValueError("in89 公告結構異常")
    items = [_event(row, theater, venue, section) for row in detail["rows"]]
    return [item for item in items if item], detail["pages"] == 1


def collect(fetch, today):
    page = BeautifulSoup(fetch(SOURCE.url), "html.parser")
    theaters = {option["value"]: option.get_text(strip=True)
                for option in page.select("#dropTheater option[value]") if option["value"]}
    if not theaters or not all(re.fullmatch(r"[0-9]{1,6}", code) for code in theaters):
        raise ValueError("無法辨識 in89 分館")
    events, complete = {}, True
    for theater, venue in theaters.items():
        for section in ("activities", "news"):
            url = (f"{SOURCE.url}api/news.aspx?TheaterId={theater}"
                   f"&theater_group_id={theater}&type={section}")
            try:
                items, done = _read(fetch(url), theater, venue, section)
                complete &= done
                for item in items:
                    events.setdefault(item["id"], item)
            except (ValueError, RuntimeError, KeyError, TypeError, AttributeError):
                complete = False
    return result(list(events.values()), complete)
