"""百老匯影城官方「影城活動」清單與單筆公告，兌換日不當成場次日"""

from hashlib import sha256
import json
import re

from bs4 import BeautifulSoup

from ..registry import SOURCES
from ..validation import calendar_day, check_url, require
from .offers import NO_GIFT, clean, collect_details, period, week_number


SITE = "https://www.broadway-cineplex.com.tw/"
POSTER = re.compile(r"(?:即可兌換|贈送?|即送)\s*「([^「」]{0,90}海報[^「」]{0,35})」")
FINISHED = re.compile(r"已(?:全數|全部)?(?:贈送完畢|送完|贈完|兌換完畢|兌完|售罄|發完)")
# 2026/12/21 逐張核對，僅完整符合當時公告時才能補用圖上資訊
IMAGE_FACTS = {
    3515: ("89fbe682bbc4091d79945d5dffc5ab3316c0da3dbd104e857a85ae26c5636a12",
           "2026-12-18", "2026-12-26", 7, "限 2D 一般場"),
    3529: ("cbaefbb8f091afc8a06166fb8baf881c03c475bcb1d11b3753e7bc57f783326a",
           "2026-12-18", "2026-12-24", 5, "限 2D、Dolby Atmos、D-Box、MX4D 或 IMAX 版"),
    3530: ("222228eb5128ab9571de32091d4762784e4ae45e5a986afdb07a8bf7b7b56aa5",
           "2026-12-11", "2026-12-24", None, "第 3 至 4 週，限活動期間電影票"),
    3533: ("b3d16b296a80be2923a5836c10d835f787e1456551c28a065bd83feaa7c69f90",
           "2026-12-18", "2026-12-24", 4, "限活動期間電影票"),
    3542: ("1ef98c3376cc4da8ac2f9582f2f36a7fb676dfd0a07c2848548f37645806bc0a",
           "2026-12-16", None, 1, "任一版本"),
    3543: ("21a686533ad665a4163c375c485640807334def22be9de735de6edbb9695af5a",
           "2026-12-15", "2026-12-21", 1, "限活動期間電影票"),
}


def fingerprint(detail):
    fields = [detail.get(k) for k in ("NewsID", "Title", "Img2", "ReleaseDate", "Description")]
    return sha256(json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _ids(reply):
    require(isinstance(reply, dict) and reply.get("status") is True and
            isinstance(reply.get("newsdata"), list), "百老匯活動列表格式不符")
    ids = {}
    for group in reply["newsdata"]:
        require(isinstance(group, dict) and "object1" in group and
                group.keys() <= {"object1", "object2", "object3"}, "百老匯列表未列出公告")
        for name, item in group.items():
            sid = item.get("newsID") if isinstance(item, dict) else None
            require(type(sid) is int and 0 <= sid <= 9999999999 and sid not in ids, "活動編號不符")
            # 官網每列三格，末列只顯示第二、三格編號大於零的活動
            if sid == 0 and name != "object1":
                continue
            require(sid > 0, "缺少活動編號")
            ids[sid] = None
    return ids


def _image(raw):
    try:
        check_url(SOURCES["broadway"], raw, image=True)
    except ValueError:
        return None
    return raw if raw.startswith(SITE + "img_web/news/") else None


def _read(sid, reply):
    detail = reply.get("Data") if isinstance(reply, dict) else None
    require(isinstance(detail, dict) and reply.get("Success") is True and
            type(detail.get("NewsID")) is int and detail["NewsID"] == sid, "百老匯活動明細不符")
    title, html = detail.get("Title"), detail.get("Description")
    require(isinstance(title, str) and title.strip() and isinstance(html, str), "活動內容格式不符")
    published = calendar_day(detail.get("ReleaseDate"))
    body = clean(BeautifulSoup(html, "html.parser").get_text(" ", strip=True))
    require(body, "活動缺少說明")
    text = re.sub(r"\s+", "", title + body)
    if NO_GIFT.search(text) or FINISHED.search(text):
        return []
    lead = body.partition("注意事項")[0]
    if re.search(r"抽獎|抽中|得獎名單", title + lead):
        return []
    poster = POSTER.search(lead)
    if not poster:
        require("海報" not in lead and ("特典" not in title or re.search(r"贈|兌換|入場禮", lead)),
                "百老匯特典內容待核")
        return []
    require(not POSTER.search(body, poster.end()), "同一公告有多個領取方案")
    movie = re.search(r"《([^《》]{1,160})》", title)
    require(movie and "購買" in lead and "電影票" in lead, "海報活動未列出電影或票種")
    offer = lead[:poster.start()].partition("購買")[2]
    start, end, dates = period(offer, published)
    week = week_number(title)
    sessions = "指定時間場次" if "指定時間" in offer else None
    if weeks := re.fullmatch(r"W([1-9]\d?)(?:\s*[-~–]\s*([1-9]\d?))?", clean(title[movie.end():]), re.I):
        if weeks[2]:
            require(int(weeks[1]) < int(weeks[2]), "百老匯特典週次逆序")
            sessions = f"第 {weeks[1]} 至 {weeks[2]} 週" + (f"，{sessions}" if sessions else "")
        else:
            week = int(weeks[1])

    summary = []
    if counts := re.search(r"電影票\s*(\d+)\s*張", offer):
        if gift := re.match(r"\s*(\d+)\s*([組張])", lead[poster.end():]):
            summary.append(f"購買 {counts[1]} 張電影票可換 {gift[1]} {gift[2]}")
    if variants := re.search(r"(\d+)組(\d+)款", lead):
        summary.append(f"{variants[1]} 組 {variants[2]} 款")
    if begins := re.search(r"(\d{1,2}/\d{1,2})\s*開放兌換", lead):
        summary.append(f"{begins[1]} 開放兌換")
    if limit := re.search(r"每人限兌換[一二兩三四五六七八九十\d]+[組張]", lead):
        summary.append(limit[0])
    if "送完為止" in body:
        summary.append("送完為止")
    if "團劃/包廳、影城免費兌換券、影城特殊活動票券恕不適用" in text:
        summary.append("團劃、包廳、影城免費兌換券及特殊活動票券不適用")

    image = _image(detail.get("Img2"))
    facts = IMAGE_FACTS.get(sid)
    if facts and facts[0] == fingerprint(detail):
        _, start, end, week, sessions = facts
        summary.append("日期與場次取自 2026/12/21 人工核對的活動圖")
    elif not start:
        summary.append("適用日期與場次請核對官網活動圖" if image else "適用日期與場次請核對官網")
    return [{
        "id": f"broadway-{sid}", "movie": movie[1].strip(), "gift": poster[1].strip(),
        "week": week, "start": start, "end": end, "dates": dates, "venues": [], "sessions": sessions,
        "description": "，".join(summary) or "購買電影票可兌換海報，詳細條件依官網公告",
        "url": f"{SITE}news-info.html?sid={sid}", "image": image,
        "imageKind": "announcement" if image else None,
    }]


def collect(fetch, today):
    ids = _ids(json.loads(fetch(SITE + "News/GetSPNews")))

    def read(sid):
        return _read(sid, json.loads(fetch(f"{SITE}News/GetNewsInfo/{sid}")))

    return collect_details(ids, read)
