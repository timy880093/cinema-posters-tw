"""台鋁以活動明細的購票條件判斷海報，略過退票規則內的通用字樣"""

from datetime import date
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..registry import SOURCES
from .offers import DATE, WEEK, announcement, clean, collect_details, period

SOURCE = SOURCES["mld"]
EXCLUDED = re.compile(r"已(?:全數|全部)?(?:(?:贈送?|送|兌換)(?:完|一空)|售罄|結束)|"
                      r"不再贈|不贈|抽獎|抽中|得獎名單")
GIFT = re.compile(r"(?:贈送?(?!品)|即(?:可)?(?:獲得|得)|兌換)\s*[【「]?[^】」,，。]{0,64}海報")
QUANTITY = re.compile(r"購買\s*([0-9乙一二三四五六七八九十]{1,3}張)《[^》]{1,160}》電影票\s*"
                      r"贈送?【[^】]{1,120}】\s*([0-9乙一二三四五六七八九十]{1,3}[張份組套])")


def _description(event, notes):
    summary = event["description"].removeprefix(f"《{event['movie']}》特典 ")
    if quantity := QUANTITY.search(summary):
        tickets, gifts = (raw.replace("乙", "1") for raw in quantity.groups())
        terms = f"購買本片電影票{tickets}，可領海報{gifts}"
        summary = summary[:quantity.start()] + terms + summary[quantity.end():]
    summary = summary.replace(" 數量有限,送完為止", "，送完為止").replace(",", "，")
    restrictions = [clean(line).lstrip("・").replace("恕不適用本活動", "不適用").replace("適用本活動", "適用")
                    for line in notes.splitlines() if "適用本活動" in line]
    return "，".join([summary, *restrictions])


def _detail(fetch, today, item):
    key, expected = item
    url = urljoin(SOURCE.url, f"eventContent.php?MN={key}")
    page = BeautifulSoup(fetch(url), "html.parser")
    title = page.select_one("#eventConBox .titlehd")
    when = page.select_one("#eventConBox .date")
    paragraphs = page.select("#eventConBox p")
    if not title or clean(title.get_text()) != expected or not when or not paragraphs:
        raise ValueError("台鋁活動明細與列表不符")
    label = clean(when.get_text()).removeprefix("日期:").strip().replace(".", "/")
    if not re.fullmatch(r"20\d\d/\d{1,2}/\d{1,2}(?:\s*[~-]\s*20\d\d/\d{1,2}/\d{1,2})?", label):
        raise ValueError("台鋁公告期間格式不符")
    start, end, _ = period("活動日期:" + label, today)
    text = "\n".join(p.get_text("\n", strip=True) for p in paragraphs)
    offer, _, notes = text.partition("注意事項")
    if EXCLUDED.search(expected + text):
        return []
    terms = clean(offer)
    if not terms or ("海報" in expected and "海報" not in terms):
        raise ValueError("台鋁活動缺少可核對的文字說明")
    gifts = GIFT.findall(terms)
    if not gifts:
        return []
    movies = set(re.findall(r"《([^《》]{1,160})》", offer))
    if len(movies) != 1 or len(gifts) != 1 or len(WEEK.findall(terms)) > 1:
        raise ValueError("台鋁同頁方案無法分別確認")
    movie = movies.pop().strip()
    if clean(movie) not in expected:
        raise ValueError("片名與台鋁公告不符")
    # 列表 img.src 為套版占位圖，活動宣傳圖只取明細的官方輪播圖
    slide = page.select_one(".slides-container img[src]")
    image = slide["src"] if slide and re.fullmatch(
        r"/Upload/CMA/Act/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)", slide["src"], re.I
    ) else None
    event = announcement(f"mld-{key}", url, expected, offer, date.fromisoformat(start), image, [SOURCE.name])
    if not event:
        return []
    event["description"] = _description(event, notes)
    event["movie"] = movie
    if not DATE.search(terms) and start != end:
        event.update(start=start, end=end)
    return [event]


def collect(fetch, today):
    html = fetch(SOURCE.url)
    count = re.search(r"""\bvar\s+PageCount\s*=\s*['"]([1-9][0-9]?)['"]""", html)
    if not count or int(count[1]) > 12:
        raise ValueError("台鋁列表頁數不明或超出限制")
    entries = {}
    complete = True
    for number in range(1, int(count[1]) + 1):
        try:
            if number > 1:
                html = fetch(urljoin(SOURCE.url, f"GetTopicMore.php?ToPage={number}"))
            page = BeautifulSoup(html, "html.parser")
            tiles = page.select("#eventContent .grid.item" if number == 1 else ".grid.item")
            before = len(entries)
            for tile in tiles:
                link = tile.select_one(".photo a[href]")
                title = tile.select_one(".title")
                key = link and re.fullmatch(r"/?eventContent\.php\?MN=([0-9]{1,10})", link["href"])
                if not key or not title or not clean(title.get_text()):
                    raise ValueError("台鋁活動連結或名稱異常")
                entries[key[1]] = clean(title.get_text())
            if len(entries) == before:
                raise ValueError("台鋁活動列表空白或重複")
        except (ValueError, RuntimeError):
            complete = False
            break
    events, details_ok = collect_details(entries.items(), lambda item: _detail(fetch, today, item))
    if not complete and not events:
        raise ValueError("台鋁活動列表不完整")
    return events, complete and details_ok
