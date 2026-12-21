"""威尼斯最新活動，使用明細的發佈年份判讀跨年週次"""

import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .offers import announcement, clean, collect_details, split_venues


INDEX = "https://www.venice-cinemas.com.tw/news.php?PID=2"
DETAIL = "https://www.venice-cinemas.com.tw/news-view.php?sn="


def collect(fetch, today):
    links = {}
    listing = INDEX
    number = 1
    while True:
        page = BeautifulSoup(fetch(listing), "html.parser")
        found = False
        next_url = f"{INDEX}&page={number + 1}"
        next_page = False
        for link in page.select("a[href]"):
            url = urljoin(INDEX, link["href"])
            if url == next_url:
                next_page = True
            if not url.startswith(DETAIL) or not re.fullmatch(r"\d{1,10}", key := url[len(DETAIL):]):
                continue
            found = True
            img = link.find("img", src=True)
            if img or key not in links:
                links[key] = img["src"] if img else None
        if not found:
            raise ValueError("威尼斯公告列表結構不符")
        if not next_page:
            break
        if len(links) + number >= 90:
            break
        number += 1
        listing = next_url

    def read(key):
        url = DETAIL + key
        page = BeautifulSoup(fetch(url), "html.parser")
        text = clean(page.get_text(" ", strip=True))
        published = re.search(r"發[佈布]日期\s*:\s*(\d{4}-\d{2}-\d{2})", text)
        if not published:
            raise ValueError("威尼斯公告缺少發佈日期")
        title = next((h.get_text(" ", strip=True) for h in page.select("h1,h2,h3,h4")
                      if "《" in h.get_text()), "")
        body = re.split("《注意事項》|回列表|回上一頁|返回列表", text[published.end():])[0]
        meta = page.select_one('meta[property="og:image"][content]')
        image = links[key] or (meta["content"] if meta else None)
        event = announcement(f"venice-{key}", url, title, body, date.fromisoformat(published[1]),
                             image, ["中壢威尼斯影城"])
        return split_venues(event, body, today)

    events, complete = collect_details(links, read)
    return events, complete and not next_page
