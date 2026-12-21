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

PAIR_ANN = """
<div class="hs_forum4">專題影展</div>
<div class="hs_forum5"><strong>乙片 Film B</strong><br>
日期:12.19(六)、12.24(四)、12.25(五)<br>
※單一票價NT 500，含甲角、乙角兩款特典各乙張。<br></div>
"""
PAIR_BOARD = PAGE + """
<div class="col-12"><h4>【館慶《乙片》加場公告】</h4>
・12/25(五) 15:10<br>・12/27(日) 12:30<br>
1. 一般票價無特典贈品<br>2. 雙海報套票組，含《乙片》電影票1張及A3海報1組2張。此套票僅限500元單一票價，每人限換2套。
</div>
"""
PAIR_TIMES = """
<table id="20261219"><tr><td>14:10</td><td>乙片 (海報場)</td></tr></table>
<table id="20261224"><tr><td>19:20</td><td>乙片 (海報場)</td></tr></table>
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

    def test_cross_reference_two_gifts_only_for_matching_anniversary_sessions(self):
        items, complete = self.collect(PAIR_ANN, PAIR_BOARD, PAIR_TIMES)
        self.assertTrue(complete)
        for day, hour in [(19, "14:10"), (24, "19:20"), (25, "15:10"), (27, "12:30")]:
            with self.subTest(day=day):
                stamp = f"2026-12-{day}"
                item, = [e for e in items if stamp in (e["dates"] or [e["start"]])]
                self.assertIn(hour, item["sessions"])
                self.assertIn("500", item["description"])
                self.assertIn("海報", item["gift"])
                if day <= 25:
                    self.assertIn("甲角、乙角", item["description"])
                else:
                    self.assertNotIn("甲角、乙角", item["description"])
                if day >= 25:
                    self.assertIn("一般票不含特典", item["description"])
                else:
                    self.assertNotIn("一般票", item["description"])

    def test_cannot_infer_posters_from_unrelated_or_mismatched_offers(self):
        for board in [PAGE, PAIR_BOARD.replace("乙片", "丙片"),
                      PAIR_BOARD.replace("12/25", "12/26"), PAIR_BOARD.replace("500", "300"),
                      PAIR_BOARD.replace("1組2張", "1組3張")]:
            items, _ = self.collect(PAIR_ANN, board, PAIR_TIMES)
            self.assertFalse(any("甲角、乙角" in e["description"] for e in items))

    def test_declined_or_finished_giveaways_are_not_revived_by_schedule(self):
        for desc in ["本場不贈送海報，請勿索取", "隨票贈送A3海報，已全數送完",
                     "隨票贈送A3海報。<br>※特典已售罄", "隨票贈送A3海報，現已停止發放",
                     "隨票贈送A3海報。<br>海報已全數送完"]:
            with self.subTest(desc=desc):
                ann = EVENTS.replace("單一票價NT350，隨票贈送A3特別版海報乙張", desc)
                items, _ = self.collect(ann)
                self.assertNotIn("甲片", [e["movie"] for e in items])

    def test_sold_out_interval_covers_interior_days_but_not_later_screenings(self):
        ann = EVENTS.replace("12.21(一)、12.25(五)、12.27(日)", "12.21-12.27")
        ann = ann.replace("A3特別版海報乙張", "A3特別版海報乙張，已全數送完")
        schedule = SCREENINGS + SCREENINGS.replace("20261225", "20261228")
        items, complete = self.collect(ann, schedule=schedule)
        self.assertTrue(complete)
        self.assertEqual([e["start"] for e in items if e["movie"] == "甲片"], ["2026-12-28"])

    def test_sold_out_dates_override_previous_bulletin(self):
        ann = PAIR_ANN.replace("各乙張", "各乙張，海報已全數送完")
        items, complete = self.collect(ann, PAIR_BOARD, PAIR_TIMES)
        self.assertTrue(complete)
        self.assertEqual([e["start"] for e in items], ["2026-12-27"])

    def test_only_affected_dates_removed_from_grouped_bulletin(self):
        ann = PAIR_ANN.replace("各乙張", "各乙張，海報已全數送完")
        board = PAIR_BOARD.replace("12/25(五) 15:10", "12/25(五)、12/26(六)、12/28(一) 放映場次")
        items, _ = self.collect(ann, board, PAIR_TIMES)
        grouped, = [e for e in items if e["dates"]]
        self.assertEqual(grouped["dates"], ["2026-12-26", "2026-12-28"])
        self.assertEqual((grouped["start"], grouped["end"]), ("2026-12-26", "2026-12-28"))
        self.assertNotIn("2026-12-25", grouped["sessions"])

    def test_regular_ticket_exclusion_does_not_override_explicit_poster_package(self):
        ann = PAIR_ANN.replace("單一票價", "一般票不贈送海報，單一票價")
        items, _ = self.collect(ann, PAIR_BOARD, PAIR_TIMES)
        event, = [e for e in items if e["start"] == "2026-12-25"]
        self.assertIn("甲角、乙角", event["description"])
        self.assertIn("一般票不含特典", event["description"])

    def test_stock_disclaimer_and_ticket_specific_exclusions(self):
        for offer in ["一般票不贈送海報，購買特典套票贈送A3海報，數量有限送完為止",
                      "一般票不送海報，但套票有送A3海報，售完為止"]:
            with self.subTest(offer=offer):
                ann = EVENTS.replace("單一票價NT350，隨票贈送A3特別版海報乙張", offer)
                items, _ = self.collect(ann)
                item, = [e for e in items if e["movie"] == "甲片"]
                self.assertEqual(item["gift"], "A3海報")
                self.assertIn("一般票不", item["description"])
                self.assertIn("套票", item["description"])

    def test_bulletin_and_schedule_show_same_time_only_once(self):
        schedule = PAIR_TIMES.replace("20261219", "20261225").replace("14:10", "15:10")
        items, _ = self.collect(PAIR_ANN, PAIR_BOARD, schedule)
        event, = [e for e in items if e["start"] == "2026-12-25"]
        self.assertEqual(event["sessions"].count("15:10"), 1)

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
