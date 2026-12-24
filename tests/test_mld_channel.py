import unittest
from datetime import date
from unittest.mock import patch

from posters.pipeline import load_collector
from posters.registry import SOURCES
from posters.sources import mld_channel
from posters.validation import check_url

SHOP = "https://shop.mld.com.tw"
IMAGE = "https://shoplineimg.com/shop/poster"
KNOWN = [{"movie": "某片", "url": SHOP + "/products/%E6%9F%90%E7%89%87", "image": IMAGE + "/2000x.png",
          "end": "2027-01-01"}]


def tile(title="《某片》 跨年特別場", path="/products/%E6%9F%90%E7%89%87", image=IMAGE):
    return (f'<product-item><a href="{path}"><img alt="{title}" data-srcset="{image}/165x.png? 165w, '
            f'{image}/360x.png? 360w"><div class="title">{title}</div></a></product-item>')


def listing(*tiles):
    return "<h1>市集／影城活動報名</h1>" + "".join(tiles)


class MldChannelTests(unittest.TestCase):
    def run_list(self, html, today=date(2026, 12, 25)):
        def fetch(url):
            self.assertEqual(url, SOURCES["mld"].channel)
            return html

        with patch.object(mld_channel, "read_json", return_value=KNOWN):
            return mld_channel.collect(fetch, today)

    def test_reviewed_screening_matches_and_markets_are_ignored(self):
        market = tile("【台鋁市集】市集報名", "/products/market", "https://shoplineimg.com/shop/market")
        self.assertEqual(self.run_list(listing(tile(), market)), ([], True))

    def test_new_changed_or_missing_screening_requires_review(self):
        for html in ("", "<h1>忙碌中</h1>", listing(), listing(tile(), tile("《新片》 特別場", "/products/new")),
                     listing(tile(image="https://shoplineimg.com/shop/other")),
                     listing(tile(), tile("【台鋁市集】《新片》特別場", "/products/new")),
                     listing(*[tile()] * 24),
                     listing(tile("《別片》 特別場")), listing(tile(path="//bad.example/products/x")),
                     listing(tile().replace("data-srcset", "data-other"))):
            with self.subTest(html=html), self.assertRaises(ValueError):
                self.run_list(html)

    def test_finished_screening_may_be_delisted(self):
        self.assertEqual(self.run_list(listing(), date(2027, 1, 1)), ([], True))

    def test_channel_is_limited_to_its_own_source(self):
        self.assertIs(load_collector(SOURCES["mld"]), mld_channel.collect)
        check_url(SOURCES["mld"], KNOWN[0]["url"])
        check_url(SOURCES["mld"], KNOWN[0]["image"], image=True)
        for source, url in (("spot", KNOWN[0]["url"]), ("mld", KNOWN[0]["image"]),
                            ("mld", "https://shop.mld.com.tw.bad.example/products/x")):
            with self.subTest(url=url), self.assertRaises(ValueError):
                check_url(SOURCES[source], url)
