"""新光的公告詳情在同頁的對話框中，部分縮圖無法公開讀取"""

import re

from bs4 import BeautifulSoup

from .offers import announcement, collect_details, image_url, split_venues


INDEX = "https://www.skcinemas.com/News/News"


def collect(fetch, today):
    page = BeautifulSoup(fetch(INDEX), "html.parser")
    entries = {}
    for button in page.select('[data-bs-target^="#newsModal-"]'):
        if match := re.fullmatch(r"#newsModal-(\d+)", button["data-bs-target"]):
            entries[match[1]] = button
    if not entries:
        raise ValueError("新光未讀到公告列表")

    def read(key):
        target = f"newsModal-{key}"
        article = page.select_one(f"#{target} .modal-body")
        if not article:
            raise ValueError("新光公告缺少內容")
        title = entries[key].get_text(" ", strip=True)
        image = None
        for img in [*article.select("img[src]"), *entries[key].select("img[src]")]:
            src = img["src"].replace("\\", "/")
            if image := image_url(INDEX, src):
                break
        event = announcement(
            f"sk-{key}", INDEX, title, article.get_text(" ", strip=True), today, image
        )
        return split_venues(event, article.get_text(" ", strip=True), today)

    return collect_details(entries, read)
