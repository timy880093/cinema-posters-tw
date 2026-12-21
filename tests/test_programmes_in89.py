import json
import unittest
from datetime import date

from posters.sources import in89

URL = "https://www.in89cinemax.com/"
INDEX = '<select id="dropTheater"><option value="16">高雄大立_in89豪華影城</option></select>'
NONE = '{"errorcode":"1","desc":"查無資料"}'
ITEM = dict(new_id="20", theater_group_id="16", new_title="《某片》第二週特典",
            new_detail="<p>活動日期：12/22、12/24</p><p>限數位 2D 場次</p><p>購票贈 A3 海報一張</p>",
            new_photo="https://img.in89cinemax.com/files/news/p.jpg",
            new_start="2026-12-10", new_end="2026-12-31")


def feed(item=ITEM):
    return json.dumps({"errorcode": "0", "detail": {"pages": 1, "nowpage": 1, "rows": [item]}})


class In89Test(unittest.TestCase):
    def collect(self, activities, news=NONE, index=INDEX):
        def fetch(url):
            if url == URL:
                return index
            self.assertTrue(url.startswith(URL + "api/news.aspx?TheaterId=16&theater_group_id=16&type="))
            return activities if url.endswith("activities") else news

        return in89.collect(fetch, date(2026, 12, 21))

    def test_poster_uses_activity_dates(self):
        events, complete = self.collect(feed())
        self.assertTrue(complete)
        item, = events
        self.assertEqual(item["movie"], "某片")
        self.assertEqual(item["venues"], ["高雄大立_in89豪華影城"])
        self.assertEqual(item["week"], 2)
        self.assertEqual(item["dates"], ["2026-12-22", "2026-12-24"])
        self.assertIn("數位 2D", item["sessions"])
        self.assertEqual(item["imageKind"], "announcement")
        self.assertEqual(item["url"], URL + "news_detail.aspx?TheaterId=16&type=activities&id=20")

    def test_wrong_location_and_partial(self):
        self.assertFalse(self.collect(feed(), "暫停供應")[1])
        with self.assertRaises(ValueError):
            self.collect(feed(dict(ITEM, theater_group_id="17")))

    def test_no_results_and_unrelated_promotion(self):
        self.assertEqual(self.collect(NONE), ([], True))
        for message in ["購買電影票贈造型杯", "退票時須帶回海報", "本場不贈海報"]:
            self.assertEqual(self.collect(feed(dict(ITEM, new_detail=message))), ([], True))

    def test_invalid_content_or_domain(self):
        for body in ('{"errorcode":"1","desc":"服務異常"}', "驗證中", '{"errorcode": "0"}'):
            with self.assertRaises(ValueError):
                self.collect(body)
        with self.assertRaises(ValueError):
            self.collect(NONE, index=INDEX.replace("16", "https://bad.example/"))
        (item,), _ = self.collect(feed(dict(ITEM, new_photo="http://10.0.0.1/x.jpg")))
        self.assertIsNone(item["image"])

    def test_sold_out_and_other_promotions(self):
        self.assertEqual(self.collect(feed(dict(ITEM, new_title="《某片》首週贈海報",
                                                new_detail="贈品已送完"))), ([], True))
