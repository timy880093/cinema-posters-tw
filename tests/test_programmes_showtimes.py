import unittest
from datetime import date

from posters.sources import showtimes
from posters.sources.programme import period, week

TODAY = date(2026, 12, 21)
INDEX = "https://www.showtimes.com.tw/programs/"
LIST = '<ul class="seo-movie-list"><li><a href="/programs/1/">某片 聖誕場</a></li></ul>'
DETAIL = """
<section class="seo-hero"><img class="seo-poster" src="https://assets.showtimes.com.tw/images/1.jpg"
 alt="某片 電影海報"><h1>某片 聖誕場</h1><ul class="seo-meta"><li>上映日期：2026-12-31</li></ul></section>
<article class="seo-card"><h2>劇情簡介</h2><div>
此特別場每人限購2張<br>【售票時間】12/21 (一)15:00起<br>【放映版本】2D<br>
【活動日期】12/25 (五)<br>【活動影城】大巨蛋秀泰、文心秀泰<br>
【活動內容】$400 / 人<br>1 張 電影票、1 張 聖誕場限定海報、1 杯 飲料 (贈品將於 入場時 發放)
</div></article>
<article class="seo-card"><h3>大巨蛋秀泰影城</h3><p>12月25日週五</p>
<div class="seo-showtime-grid"><span class="t">19:00</span></div>
<h3>台中文心秀泰影城</h3><p>12月25日週五</p>
<div class="seo-showtime-grid"><span class="t">20:20</span></div></article>
"""
MAPPED = DETAIL.replace(
    "【活動日期】12/25 (五)<br>【活動影城】大巨蛋秀泰、文心秀泰",
    "【活動日期 / 影城】<br>🔺12/22 (二)、12/25 (五)：大巨蛋秀泰<br>🔺12/22 (二)：文心秀泰、甲館",
)
MIDNIGHT = """
<section class="seo-hero"><h1>夜航 午夜場</h1><p class="seo-meta">上映日期：2026-12-18</p></section>
<article class="seo-card"><h2>劇情簡介</h2><div>
【售票時間】12/13 中午<br>【放映版本】4DX、Dolby Vision+Atmos<br>【活動影城】甲館<br>
【活動日期】12/20 (日) 凌晨、12/21 (一) 凌晨<br>【活動內容】<br>
※ 特典領取期間：2026/12/19 24:00 – 12/21 24:00 ※<br>
(1) 凡購買 4DX 指定午夜場次，可兌換：1 張 星光海報、1 份小卡<br>
(2) 凡購買 Dolby Vision+Atmos 指定午夜場次，可兌換：1 份小卡
</div></article>
<article class="seo-card"><h3>甲館</h3><p>12月20日</p>
<div class="seo-showtime-grid"><span class="t">01:20</span></div></article>
"""


class ProgrammeTest(unittest.TestCase):
    def test_explicit_dates(self):
        dates = ["2026-12-25", "2027-01-01"]
        self.assertEqual(period("2026/12/25(五)、2027/1/1(五)", 2026),
                         {"start": dates[0], "end": dates[1], "dates": dates})
        self.assertEqual(period("12.25~12.31", 2026),
                         {"start": "2026-12-25", "end": "2026-12-31", "dates": []})
        self.assertIsNone(period("12/25 起", 2026)["end"])
        self.assertIsNone(period("未公告", None)["start"])
        with self.assertRaises(ValueError):
            period("2/30", 2026)

    def test_days_with_omitted_month(self):
        for raw in ["活動日期12/22、24、26", "12/22(二)、24(四)、26(六)",
                    "12月22日、24日、26日", "12/22、24、12/26"]:
            with self.subTest(raw=raw):
                self.assertEqual(period(raw, 2026), dict(
                    start="2026-12-22", end="2026-12-26",
                    dates=["2026-12-22", "2026-12-24", "2026-12-26"]))
        for raw in ["12/30、2", "12/22、24？", "12/25、32"]:
            self.assertEqual(period(raw, 2026), dict(start=None, end=None, dates=[]))
        self.assertEqual(period("12/22、20:30", 2026)["end"], "2026-12-22")

    def test_weeks(self):
        self.assertEqual(week("首週特典"), 1)
        self.assertEqual(week("第二週特典"), 2)
        self.assertEqual(week("第７周"), 7)
        self.assertIsNone(week("上映25週年"))


class ShowtimesTest(unittest.TestCase):
    def collect(self, detail=DETAIL, listing=LIST):
        pages = {INDEX: listing, INDEX + "1/": detail}
        return showtimes.collect(pages.__getitem__, TODAY)

    def test_different_venues_and_times(self):
        events, complete = self.collect()
        self.assertTrue(complete)
        self.assertEqual(len(events), 2)
        self.assertNotEqual(events[0]["id"], events[1]["id"])
        for item in events:
            self.assertEqual(item["movie"], "某片")
            self.assertIn("聖誕場", item["sessions"])
            self.assertIn("2D", item["sessions"])
            self.assertIn("400", item["description"])
            self.assertIn("限購2張", item["description"])
            self.assertIn("入場", item["description"])
            self.assertIn("聖誕場限定海報", item["gift"])
            self.assertEqual(item["imageKind"], "movie")
            self.assertEqual(item["start"], "2026-12-25")
            self.assertEqual(item["end"], "2026-12-25")
            self.assertEqual(len(item["venues"]), 1)
            if "文心" in item["venues"][0]:
                self.assertIn("20:20", item["sessions"])
                self.assertNotIn("19:00", item["sessions"])
            else:
                self.assertIn("19:00", item["sessions"])
                self.assertNotIn("20:20", item["sessions"])

    def test_movie_image_and_refund_are_not_gifts(self):
        detail = DETAIL.replace("1 張 聖誕場限定海報、", "").replace("發放)", "發放)<br>如海報毀損恕無法退票")
        self.assertEqual(self.collect(detail), ([], True))

    def test_single_format_purchase_with_or_without_price(self):
        original = "1 張 電影票、1 張 聖誕場限定海報、1 杯 飲料 (贈品將於 入場時 發放)"
        for price in ("$400 / 人", ""):
            with self.subTest(price=price):
                detail = DETAIL.replace("$400 / 人", price).replace(original, "凡購買本片電影票1張，即贈送1張紀念海報")
                events, complete = self.collect(detail)
                self.assertTrue(complete)
                self.assertEqual(len(events), 2)
                for event in events:
                    self.assertIn("紀念海報", event["gift"])
                    self.assertIn("2D", event["sessions"])
                    self.assertIn("19:00" if "大巨蛋秀泰" in event["venues"] else "20:20", event["sessions"])
                    if price:
                        self.assertIn(price, event["description"])
                    self.assertNotIn("None", event["description"])

    def test_unmatched_multiple_formats_do_not_share_one_gift(self):
        for rules in ("【放映版本】2D、4DX", "【放映版本 / 影城 / 票價】<br>2D：甲館<br>4DX：乙館"):
            with self.subTest(rules=rules), self.assertRaises(ValueError):
                self.collect(DETAIL.replace("【放映版本】2D", rules))

    def test_unsafe_image_and_two_dates(self):
        detail = DETAIL.replace("12/25 (五)", "12/22 (二)、12/25 (五)").replace("、文心秀泰", "")
        events, _ = self.collect(detail.replace("assets.showtimes.com.tw", "127.0.0.1"))
        self.assertIsNone(events[0]["image"])
        self.assertIsNone(events[0]["imageKind"])
        self.assertEqual(events[0]["dates"], ["2026-12-22", "2026-12-25"])

    def test_partial_and_structural_failure(self):
        listing = LIST.replace("</ul>", '<li><a href="/programs/2/">乙</a></li></ul>')
        def fetch(url):
            if url == INDEX + "2/":
                raise RuntimeError("連線失敗")
            return listing if url == INDEX else DETAIL

        self.assertFalse(showtimes.collect(fetch, TODAY)[1])
        for detail, listing in [("暫停服務", LIST), (DETAIL, "忙碌中"),
                                (DETAIL, LIST.replace("/programs/1/", "//bad.example/"))]:
            with self.subTest(listing=listing):
                with self.assertRaises(ValueError):
                    self.collect(detail, listing)

    def test_combined_venue_and_date_filter(self):
        detail = DETAIL.replace("12/25 (五)", "12/22 (二)、12/25 (五)")
        detail = detail.replace("12月25日週五", "12月22日週二", 1)
        events, complete = self.collect(detail)
        self.assertTrue(complete)
        self.assertEqual(len(events), 2)
        for event in events:
            day = "2026-12-22" if "大巨蛋秀泰" in event["venues"] else "2026-12-25"
            self.assertEqual((event["start"], event["end"]), (day, day))

    def test_repeated_activity_blocks_do_not_mix_rules(self):
        detail = DETAIL.replace("【活動日期】", "【活動日期】12/22<br>【活動影城】岡山秀泰<br>【活動日期】")
        with self.assertRaises(ValueError):
            self.collect(detail)

    def test_unknown_year_preserves_announced_month_and_day(self):
        events, _ = self.collect(DETAIL.replace("2026-12-31", "2027-01-04"))
        self.assertIsNone(events[0]["start"])
        self.assertIn("12/25", events[0]["sessions"])

    def test_explicit_venue_rows_keep_all_announced_days(self):
        events, complete = self.collect(MAPPED)
        self.assertTrue(complete)
        self.assertEqual(len({e["id"] for e in events}), 3)
        sites = {e["venues"][0]: e for e in events}
        self.assertEqual(sites["大巨蛋秀泰"]["dates"], ["2026-12-22", "2026-12-25"])
        self.assertIn("19:00", sites["大巨蛋秀泰"]["sessions"])
        for venue in ("文心秀泰", "甲館"):
            item = sites[venue]
            self.assertEqual(item["start"], "2026-12-22")
            self.assertEqual(item["end"], "2026-12-22")
            self.assertNotIn("20:20", item["sessions"])
            self.assertIn("2D", item["sessions"])
            self.assertIn("開賣 12/21", item["description"])

    def test_same_venue_on_separate_date_rows(self):
        events, complete = self.collect(MAPPED.replace("🔺12/22 (二)：文心秀泰、甲館",
                                                       "🔺12/26 (六)：大巨蛋秀泰、甲館"))
        self.assertTrue(complete)
        sites = {e["venues"][0]: e for e in events}
        self.assertEqual(len(events), 2)
        self.assertEqual(sites["大巨蛋秀泰"]["dates"], ["2026-12-22", "2026-12-25", "2026-12-26"])
        self.assertEqual(sites["甲館"]["start"], "2026-12-26")

    def test_venue_rows_unknown_year_and_invalid_assignments(self):
        events, _ = self.collect(MAPPED.replace("2026-12-31", "2027-01-01"))
        self.assertEqual(len(events), 3)
        for item in events:
            self.assertIsNone(item["start"])
            self.assertIn("12/22", item["sessions"])
            self.assertEqual("12/25" in item["sessions"], item["venues"] == ["大巨蛋秀泰"])
        for row in ("🔺12/32：甲館", "🔺12/22 甲館", "🔺12/22：", "🔺12/22、待定：甲館",
                    "🔺12/22：待定",
                    "【活動影城】甲館", "🔺12/22：大巨蛋秀泰"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.collect(MAPPED.replace("🔺12/22 (二)：文心秀泰、甲館", row))

    def test_mixed_months_or_unrecognized_heading(self):
        detail = MAPPED.replace("12/22 (二)、12/25 (五)", "1/2、12/25").replace("2026-12-31", "2027-01-02")
        events, _ = self.collect(detail)
        self.assertTrue(all(item["start"] is None for item in events))
        with self.assertRaises(ValueError):
            self.collect(MAPPED.replace("活動日期 / 影城", "活動日期 / 影城 / 場次"))

    def test_offer_by_format_excludes_other_screenings_and_pickup_dates(self):
        events, complete = self.collect(MIDNIGHT)
        self.assertTrue(complete)
        self.assertEqual(len(events), 1)
        item = events[0]
        self.assertEqual(item["gift"], "1 張 星光海報")
        self.assertEqual(item["venues"], ["甲館"])
        self.assertEqual(item["dates"], ["2026-12-20", "2026-12-21"])
        self.assertIn("4DX", item["sessions"])
        self.assertIn("午夜場", item["sessions"])
        self.assertNotIn("Dolby", str(item))
        self.assertNotIn("01:20", item["sessions"])
        self.assertIn("特典領取期間", item["description"])
        self.assertIn("12/19 24:00", item["description"])
        self.assertIn("開賣 12/13", item["description"])
        other = MIDNIGHT.replace("兌換：1 份小卡", "兌換：1 份小卡、不贈海報")
        self.assertEqual(self.collect(other)[0], events)

    def test_unidentified_and_ambiguous_versions(self):
        self.assertEqual(self.collect(MIDNIGHT.replace("星光海報", "貼紙")), ([], True))
        with self.assertRaises(ValueError):
            self.collect(MIDNIGHT.replace("4DX、Dolby Vision+Atmos", "").replace("凡購買 4DX", "凡購買"))
        for old, new in (("凡購買 4DX", "凡購買 IMAX"),
                         ("凡購買 4DX 指定午夜場次", "指定日"),
                         ("兌換：1 份小卡", "兌換：1 張 另一款海報"),
                         ("特典領取期間", "特典領取期間另定<br>特典領取期間")):
            with self.subTest(change=new), self.assertRaises(ValueError):
                self.collect(MIDNIGHT.replace(old, new))
