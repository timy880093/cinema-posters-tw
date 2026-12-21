"""美麗華以圖片發布活動，僅採用標題及圖說能確認的資訊"""

import re

from bs4 import BeautifulSoup

from .offers import announcement, collect_details, split_venues


INDEX = "https://www.miramarcinemas.tw/News?Category=2"


def collect(fetch, today):
    entries = {}
    page_number = 1
    while True:
        url = INDEX if page_number == 1 else f"{INDEX}&Page={page_number}"
        page = BeautifulSoup(fetch(url), "html.parser")
        tiles = page.select('li a.img[data-fancybox="images"][id][href]')
        if not tiles:
            raise ValueError("美麗華未讀到活動")
        for link in tiles:
            key = link["id"].lower()
            if not re.fullmatch(r"[a-f0-9]+(?:-[a-f0-9]+)*", key):
                raise ValueError("美麗華活動識別碼格式不符")
            entries[key] = (link, page_number)
        page_number += 1
        if not any(a.get_text(strip=True) == str(page_number)
                   for a in page.select("ul.pagination a[href]")):
            break

    def read(key):
        link, number = entries[key]
        label = link.find_parent("li").select_one(".title")
        if not label:
            raise ValueError("美麗華公告標題不存在")
        title = label.get_text(" ", strip=True)
        caption = BeautifulSoup(link.get("data-caption", ""), "html.parser").get_text(" ", strip=True)
        event = announcement(
            f"miramar-{key}", f"{INDEX}&Page={number}&NewsId={key}", title,
            caption if caption != title else "", today, link["href"], ["美麗華大直影城"],
        )
        return split_venues(event, title + " " + caption, today)

    return collect_details(entries, read)
