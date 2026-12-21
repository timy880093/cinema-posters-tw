"""檢查光點台北特典圖清單，圖片內的規則與核對時間只由人工維護"""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..__main__ import VERIFIED, read_json
from ..registry import SOURCES
from ..validation import require

INDEX = SOURCES["taipei"].url


def reviewed():
    items = read_json(VERIFIED / "taipei.json")
    known = {(item["movie"], item["image"]) for item in items}
    # 已核圖，僅有電影周邊，沒有海報
    known.add(("正義女聲", urljoin(INDEX, "images/2026_12_new19.jpg")))
    return known


def collect(fetch, today):
    page = BeautifulSoup(fetch(INDEX), "html.parser")
    gift = page.select_one("#gift")
    anchor = gift.find_parent("tr") if gift else None
    require(anchor is not None, "找不到特典清單")
    known = reviewed()
    seen = set()
    movie = None
    waiting = False
    for row in anchor.find_next_siblings("tr"):
        title = row.get_text("", strip=True)
        if title:
            match = re.fullmatch(r"●\s*《([^》]+)》\s*(?:加贈)?(?:獨家特典[!！]*)?", title)
            require(not waiting and match is not None, "特典標題或條件已異動，須重新核圖")
            movie = match[1]
            waiting = True
        for image in row.select("img"):
            src = image.get("src", "")
            if not movie and src == "images/BONUS_bar.png":
                continue
            pair = (movie, urljoin(INDEX, src))
            require(pair in known and pair not in seen and not image.get("alt", "").strip(),
                    "特典圖片已異動，須重新核圖")
            seen.add(pair)
            waiting = False
    require(seen and not waiting and seen == known, "特典清單已異動，須重新核圖")
    return [], True
