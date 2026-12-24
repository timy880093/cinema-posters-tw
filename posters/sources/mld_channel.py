"""台鋁官網不回應雲端主機，改比對官方商店的影城活動，圖上的海報條件由人工核對"""

from datetime import date
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from ..__main__ import VERIFIED, read_json
from ..registry import SOURCES
from ..validation import require

SHOP = SOURCES["mld"].channel


def collect(fetch, today):
    page = BeautifulSoup(fetch(SHOP), "html.parser")
    heading = page.select_one("h1")
    require(heading is not None and "影城活動" in heading.get_text(), "找不到台鋁商店的影城活動清單")
    known = {
        (row["url"], row["image"].rpartition("/")[0]): row for row in read_json(VERIFIED / "mld.json")
        if urlsplit(row["url"]).netloc == urlsplit(SHOP).netloc
    }
    seen = set()
    tiles = page.select("product-item")
    # 商店每頁最多 24 件，額滿時可能有下一頁，不能當作完整清單
    require(len(tiles) < 24, "台鋁商店活動可能超過一頁，須重新核對")
    for tile in tiles:
        title = tile.select_one(".title")
        link = tile.select_one('a[href^="/products/"]')
        image = tile.select_one("img[data-srcset]")
        require(title is not None and link is not None and image is not None, "台鋁商店活動格式已異動")
        name = title.get_text(strip=True)
        # 同一分類也收市集攤位報名，與電影無關
        if "市集" in name and "《" not in name:
            continue
        key = (urljoin(SHOP, link["href"]), re.split(r"[\s,]", image["data-srcset"].strip())[0].rpartition("/")[0])
        require(key in known and known[key]["movie"] in name, "台鋁商店有新活動或圖片異動，須重新核圖")
        seen.add(key)
    missing = [row for key, row in known.items() if key not in seen]
    require(all(date.fromisoformat(row["end"]) <= today for row in missing), "台鋁商店活動提前下架，須重新核對")
    return [], True
