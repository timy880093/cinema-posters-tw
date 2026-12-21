"""國賓影城好康與消息，發佈日不等於適用日期"""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .offers import announcement, collect_details, split_venues


INDEX = "https://www.ambassador.com.tw/home/EventList"
NEWS = "https://www.ambassador.com.tw/home/NewsList"


def collect(fetch, today):
    details = {}
    for listing, section in ((INDEX, "Event"), (NEWS, "News")):
        page = BeautifulSoup(fetch(listing), "html.parser")
        seen = False
        for link in page.select("a[href]"):
            match = re.fullmatch(rf"/home/{section}Content\?ID=(\d+)", link["href"])
            title = link.find("h6")
            if not match or not title:
                continue
            seen = True
            name = title.get_text(" ", strip=True)
            if "得獎名單" not in name and re.search(r"《|【|海報|贈禮|特典|特別場|購票禮", name):
                details[urljoin(listing, link["href"])] = match[1]
        if not seen:
            raise ValueError("國賓活動列表格式變動")

    def read(url):
        article = BeautifulSoup(fetch(url), "html.parser").select_one(".article-content")
        if not article or not article.h3 or not (body := article.select_one(".text")):
            raise ValueError("國賓無法辨識公告")
        image = body.find("img", src=True) or article.find("img", src=True)
        event = announcement(
            f"ambassador-{details[url]}", url, article.h3.get_text(strip=True),
            body.get_text(" ", strip=True), today, image["src"] if image else None,
        )
        return split_venues(event, body.get_text(" ", strip=True), today)

    return collect_details(details, read)
