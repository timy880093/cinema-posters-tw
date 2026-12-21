import unittest
from datetime import date

from posters.sources import spot

HOME = "https://www.spot-hs.org.tw/"
BOARD = HOME + "news/events.html"
ANNIVERSARY = HOME + "anniversary/anniversary2026.html"
TIMES = HOME + "movie/schedule.html"
MOVIES = HOME + "movie/nowplaying.html"
PAGE = """
<div class="newscon1"><h4>館內活動</h4></div>
<div class="col-12"><h4>【甲片】特別場</h4><div class="giftsimg2">
<img src="../news/images/202612/a.jpg"></div></div>
<div class="col-12"><h4>【乙片】首映</h4><img src="/poster.jpg"></div>
"""
LIST = '<a href="/anniversary/anniversary2026.html">館慶</a>'
EVENTS = """
<div class="hs_forum4">館慶限定場</div>
<div class="hs_forum5">
<strong>甲片 Film A</strong><br>日期: 12.21(一)、12.25(五)、12.27(日)<br>
※單一票價NT350，隨票贈送A3特別版海報乙張。<br>
<strong>乙片 Film B</strong><br>日期: 12.23(三)<br>※送書籤乙份。<br>
<strong>丙片 Film C</strong><br>日期: 12.24(四)<br>※隨票贈送特典海報乙張。<br>
</div>
"""
COVERS = """
<div class="nowplayingdiv"><a href="a.html"><img src="movie_images/202612/c.jpg">
<div class="nowplayingtext_title">丙片</div></a></div>
"""
SCREENINGS = """
<table id="20261225"><tr><td>18:50</td><td>甲片 (海報場)<br>Film A</td></tr>
<tr><td>19:00</td><td>乙片</td></tr></table>
"""
SPECIAL = """
<div class="hs_forum4">大師專題</div>
<div class="hs_forum5"><strong>特典套票組--------</strong><br>
放映時間:甲片12.05-12.28｜乙片12.11起上映<br>
<strong>甲片</strong><br>特別印刷｜A3 尺寸<p></p>
<strong>乙片 — 夜車版(第1週特典)</strong><br>特殊工藝｜A3 尺寸<p></p>
<strong>乙片 — 火車版(第2週特典)</strong><br>工藝｜A3 尺寸<p></p>
◎售價: NT350，含獨家典藏工藝特典海報乙張與各片一般放映場次電影票乙張。<br>
※ 一般票價均無獨家典藏特典<br>
<img src="../anniversary/anniversary2026/pic002.jpg" alt="海報">
</div>
"""


class SpotTest(unittest.TestCase):
    def collect(self, ann=EVENTS, board=PAGE, schedule=SCREENINGS):
        pages = {HOME: LIST, BOARD: board, ANNIVERSARY: ann, TIMES: schedule, MOVIES: COVERS}
        return spot.collect(pages.__getitem__, date(2026, 12, 21))

    def test_titles_dates_and_individual_images(self):
        events, complete = self.collect()
        self.assertTrue(complete)
        self.assertEqual({e["movie"] for e in events}, {"甲片", "丙片"})
        a = next(e for e in events if e["movie"] == "甲片")
        self.assertEqual(a["dates"], ["2026-12-21", "2026-12-25", "2026-12-27"])
        self.assertIn("18:50", a["sessions"])
        self.assertIn("A3特別版海報", a["gift"])
        self.assertIn("350", a["description"])
        self.assertEqual(a["imageKind"], "announcement")
        c = next(e for e in events if e["movie"] == "丙片")
        self.assertEqual(c["imageKind"], "movie")
        self.assertEqual(c["start"], c["end"])

    def test_pending_times_are_limited_to_dates_without_a_listed_poster_screening(self):
        events, _ = self.collect()
        partial = next(e for e in events if e["movie"] == "甲片")
        self.assertIn("12/25 18:50，12/21、12/27 時間待確認", partial["sessions"])
        full = SCREENINGS + SCREENINGS.replace("20261225", "20261221") + SCREENINGS.replace(
            "20261225", "20261227")
        events, _ = self.collect(schedule=full)
        announced = next(e for e in events if e["movie"] == "甲片")
        self.assertEqual(announced["id"], partial["id"])
        self.assertNotIn("待確認", announced["sessions"])
        self.assertIn("12/27 18:50", announced["sessions"])

    def test_packages_and_weeks_do_not_guess_dates(self):
        events, complete = self.collect(SPECIAL, schedule='<table id="20261221"></table>')
        self.assertTrue(complete)
        self.assertEqual(len(events), 3)
        self.assertEqual(len({item["id"] for item in events}), 3)
        for event in events:
            self.assertEqual(event["imageKind"], "gift")
            self.assertIn("350", event["description"])
            self.assertIn("套票", event["sessions"])
            if event["movie"] == "甲片":
                self.assertEqual(event["end"], "2026-12-28")
            else:
                self.assertIsNone(event["start"])
                self.assertIsNone(event["end"])
                self.assertIn({1: "夜車版", 2: "火車版"}[event["week"]], event["gift"])

    def test_no_gift_from_an_image_or_a_generic_screening(self):
        self.assertEqual(self.collect(ann=EVENTS.replace("海報", "書籤"),
                                      schedule=SCREENINGS.replace("海報場", "特別場")), ([], True))

    def test_schedule_only_and_broken_detail(self):
        events, complete = self.collect(ann="暫停服務")
        self.assertFalse(complete)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["start"], "2026-12-25")
        self.assertEqual(events[0]["url"], TIMES)
        with self.assertRaises(ValueError):
            self.collect(ann="暫停服務", board="驗證中", schedule="異常頁面")

    def test_noncontiguous_poster_variants(self):
        ann = EVENTS.replace("A3特別版海報乙張", "特典海報乙張，兩場款式不同")
        ann = ann.replace("、12.27(日)", "")
        events, _ = self.collect(ann)
        variants = [e for e in events if e["movie"] == "甲片"]
        self.assertEqual({v["start"] for v in variants}, {"2026-12-21", "2026-12-25"})
        self.assertTrue(all(v["start"] == v["end"] for v in variants))

    def test_bulletin_dates_do_not_include_presale(self):
        board = PAGE + """
        <div class="col-12"><h4>【館慶《丙片》加場公告】</h4>
        預計加場日期<br>・12/25(五) 15:10<br>・12/27(日) 12:30<br>
        ► 上列場次調整至12/21(一)15:00開賣。<br>以下2027年放映場次<br>
        ・1/15(五)、1/17(日) 放映場次，預計於1/11(一)開賣。<br>
        1. 一般票價無特典贈品<br>
        2. 雙海報套票組，含《丙片》電影票1張及A3海報1組2張。此套票僅限500元單一票價，每人限換2套。
        </div>
        """
        events, complete = self.collect(board=board)
        self.assertTrue(complete)
        extra = [e for e in events if e["url"] == BOARD]
        self.assertEqual(len(extra), 3)
        self.assertIn("15:10", extra[0]["sessions"])
        self.assertIn("12:30", extra[1]["sessions"])
        self.assertEqual(extra[2]["dates"], ["2027-01-15", "2027-01-17"])
        for event in extra:
            self.assertIn("500", event["description"])
            self.assertIn("一般票", event["description"])
            self.assertIn("2套", event["description"])
            self.assertIn("海報", event["gift"])
            self.assertEqual(event["movie"], "丙片")

    def test_confusing_other_domains_are_not_queried(self):
        board = PAGE + '<a href="https://www.spot-hs.org.tw.example/anniversary/anniversary2024.html">館慶</a>'
        _, complete = self.collect(board=board)
        self.assertTrue(complete)

    def test_imprecise_and_malformed_package_is_partial(self):
        broken = SPECIAL.replace("<strong>特典套票組--------</strong>", "特典套票組")
        items, complete = self.collect(ann=broken)
        self.assertFalse(complete)
        self.assertEqual([e["movie"] for e in items], ["甲片"])

    def test_broken_homepage_is_partial(self):
        def fetch(url):
            return {HOME: "更新中", BOARD: PAGE, TIMES: SCREENINGS, MOVIES: COVERS}[url]
        items, complete = spot.collect(fetch, date(2026, 12, 21))
        self.assertFalse(complete)
        self.assertEqual(len(items), 1)
