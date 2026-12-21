"""美麗新公告僅取固定路徑中的活動編號，不執行頁面指令"""

import re

from bs4 import BeautifulSoup

from .offers import announcement, collect_details, split_venues


INDEX = "https://www.miranewcinemas.com/News/Index?type=1"


def collect(fetch, today):
    page = BeautifulSoup(fetch(INDEX), "html.parser")
    entries = {}
    for wrapper in page.select(".content_contain[onclick]"):
        match = re.fullmatch(r"""go_page\(['"]/News/Detail\?id=(\d+)&type=1['"]\);?""",
                             wrapper["onclick"].strip())
        title = wrapper.select_one(".title")
        if not match or not title:
            raise ValueError("美麗新公告連結格式變動")
        entries[match[1]] = title.get_text(" ", strip=True)
    if not entries:
        raise ValueError("美麗新未讀到活動")

    def read(key):
        url = f"https://www.miranewcinemas.com/News/Detail?id={key}&type=1"
        article = BeautifulSoup(fetch(url), "html.parser").select_one("#rwd_news_content")
        if not article:
            raise ValueError("美麗新公告缺少內容")
        img = article.find("img", src=True)
        event = announcement(
            f"miranew-{key}", url, entries[key], article.get_text(" ", strip=True),
            today, img["src"] if img else None,
        )
        return split_venues(event, article.get_text(" ", strip=True), today)

    return collect_details(entries, read)
