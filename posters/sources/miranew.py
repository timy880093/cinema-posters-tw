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
        text = article.get_text(" ", strip=True)
        if img and not text and "海報活動" in entries[key]:
            # 條件常只寫在圖上，標題已明說是海報活動時仍列出，細節指向公告圖
            text = "海報特典的款式與兌換條件詳見公告圖片"
        event = announcement(f"miranew-{key}", url, entries[key], text, today, img["src"] if img else None)
        return split_venues(event, text, today)

    return collect_details(entries, read)
