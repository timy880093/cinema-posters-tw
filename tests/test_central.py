"""以自製小型活動測試兩個影城共用的新聞版面"""

from datetime import date
import unittest
from unittest.mock import patch

from posters.pipeline import refresh
from posters.registry import SOURCES
from posters.sources import chiayi, uch
from posters.validation import validate_event


TODAY = date(2026, 12, 21)
TITLE = "《雲端》第二週特典"
BODY = "12/20（六）～12/25（四）購買《雲端》2D 一般場電影票，贈「月色 A3 海報」乙張"
NEXT = "/news.aspx?getId=AAAAAAAAAAAAAAAA&page=2"


def path(key):
    return f"shownews.aspx?getId=AAAAAAAAAAAAAAAA&getId1={key:016X}"


def row(key, title=TITLE, day="2026.12.18", image="upload/news/S_1234.jpg"):
    return (f'<li><a href="{path(key)}"><div class="n_pic"><img src="{image}"></div>'
            f'<div class="n_title">{title}</div><div class="community_area">{day}</div></a></li>')


def listing(*rows, more=False):
    next_link = f'<a title="第2頁" href="{NEXT}">2</a>' if more else ""
    return f'<ul class="news_area">{"".join(rows)}</ul><div class="pagination">{next_link}</div>'


def detail(body=BODY, title=TITLE, day="2026.12.18"):
    return (f'<section class="show_box"><div class="show_title">{title}</div>'
            f'<div class="show_date">{day}</div><div class="text_editor">{body}</div></section>')


def collect(pages, source="uch"):
    base = SOURCES[source].url.removesuffix("news.aspx")

    def fetch(url):
        assert url.startswith(base), url
        page = pages.pop(url[len(base):])
        if page is None:
            raise RuntimeError("讀取失敗")
        return page

    return {"uch": uch, "chiayi": chiayi}[source].collect(fetch, TODAY)


def single(body=BODY, title=TITLE, source="uch"):
    events, ok = collect({"news.aspx": listing(row(1, title)), path(1): detail(body, title)}, source)
    assert ok
    return events


class CentralCinemasTest(unittest.TestCase):
    def test_full_detail_picture_replaces_thumbnail_over_https(self):
        for code, protocol in (("uch", "http"), ("chiayi", "https")):
            host = SOURCES[code].host
            src = f"{protocol}://{host}/upload/other/雲端-A3_圖 (1).jpg"
            event, = single(BODY + f'<img src="{src}"><img src="https://example.com/emoji.png">', source=code)
            self.assertEqual(event["image"], f"https://{host}/upload/other/"
                             "%E9%9B%B2%E7%AB%AF-A3_%E5%9C%96%20(1).jpg")
            self.assertEqual(event["imageKind"], "announcement")
            validate_event(dict(event, source=code, origin="automatic", checkedAt="2026-12-21T01:00:00Z"))

    def test_only_two_image_product_offers_select_the_second_picture(self):
        images = ('<img src="https://www.uch-movies.tw/upload/other/cup.jpg">'
                  '<img src="http://www.uch-movies.tw/upload/other/poster.png">')
        product = "直購價 $300，額外贈送【星光】海報"
        item, = single(product + images)
        self.assertEqual(item["image"], "https://www.uch-movies.tw/upload/other/poster.png")
        self.assertEqual(item["imageKind"], "announcement")
        for body in (BODY + images, product + images + '<img src="https://www.uch-movies.tw/upload/other/a.jpg">'):
            item, = single(body)
            self.assertEqual(item["image"], "https://www.uch-movies.tw/upload/news/S_1234.jpg")

    def test_untrusted_detail_images_keep_the_list_picture(self):
        base = "https://www.uch-movies.tw/upload/other/"
        for src in (
            "http://example.com/unrelated.jpg", "https://www.3d-movies.tw/upload/other/a.jpg",
            "https://a:b@www.uch-movies.tw/upload/other/a.jpg", "/upload/other/a.jpg",
            base + "../a.jpg", base + "sub/a.jpg", base + "a%2Fb.jpg", base + r"a\b.jpg",
            base + "a.svg", base + "a.jpg?x", base + "a.jpg#x", base + "a\nb.jpg",
        ):
            with self.subTest(src=src):
                item, = single(BODY + f'<img src="{src}">')
                self.assertEqual(item["image"], "https://www.uch-movies.tw/upload/news/S_1234.jpg")

    def test_two_hosts_use_their_own_list_picture_and_venue(self):
        for code, host, venue in (("uch", "www.uch-movies.tw", "斗六環球中華影城"),
                                  ("chiayi", "www.3d-movies.tw", "嘉義嘉年華影城")):
            event, = single(source=code)
            validate_event(dict(event, source=code, origin="automatic", checkedAt="2026-12-21T01:00:00Z"))
            self.assertEqual(event["url"], f"https://{host}/" + path(1))
            self.assertEqual(event["image"], f"https://{host}/upload/news/S_1234.jpg")
            self.assertEqual(event["imageKind"], "announcement")
            self.assertEqual(event["venues"], [venue])
            self.assertEqual((event["movie"], event["gift"], event["week"]), ("雲端", "月色 A3 海報", 2))
            self.assertIn("2D 一般場", event["sessions"])
            self.assertEqual((event["start"], event["end"]), ("2026-12-20", "2026-12-25"))

    def test_two_pages_recent_only_and_no_external_detail_or_picture(self):
        old = row(0, day="2026.11.20")
        pages = {
            "news.aspx": listing(old, row(1, image="//www.3d-movies.tw/x.jpg"), more=True),
            NEXT[1:]: listing(row(2, day="2026.11.21"), more=True),
            path(1): detail(), path(2): detail(day="2026.11.21"),
        }
        events, complete = collect(pages)
        self.assertTrue(complete)
        self.assertFalse(pages)
        self.assertEqual(len(events), 2)
        event = next(item for item in events if item["url"].endswith(path(1)))
        self.assertIsNone(event["image"])
        self.assertIsNone(event["imageKind"])
        for page in (listing(row(1)).replace(path(1), "//example.com/" + path(1)),
                     listing(row(1, day="2026.02.29")), "請稍後再試"):
            with self.subTest(page=page), self.assertRaises(ValueError):
                collect({"news.aspx": page})

    def test_partial_details_and_broken_page_are_not_complete(self):
        for bad in [None, "空白", detail(title="另一部"), detail(day="2026.12.19")]:
            events, ok = collect({"news.aspx": listing(row(1), row(2)), path(1): detail(), path(2): bad})
            self.assertEqual((len(events), ok), (1, False))
        for bad in [None, listing(row(1)), "<html>忙碌中</html>"]:
            events, ok = collect({"news.aspx": listing(row(1), more=True), NEXT[1:]: bad, path(1): detail()})
            self.assertEqual((len(events), ok), (1, False))
        with self.assertRaises(ValueError):
            collect({"news.aspx": listing(row(1)), path(1): None})

    def test_partial_refresh_does_not_restore_superseded_announcements(self):
        show = "《雲端》12/23 特別場"
        ticket = "《雲端》黑白版預售"
        followup = "【兌換公告】《雲端》黑白版特典"
        pack = "購買特別場套票，附贈「雲朵海報」"
        pages = {
            "news.aspx": listing(row(1, show), row(2, show, "2026.12.19"),
                                 row(3, ticket), row(4, followup, "2026.12.20"), row(5)),
            path(1): detail(pack, show),
            path(2): detail(pack + "，場次時間：10:30", show, "2026.12.19"),
            path(3): detail("購買 12/16 起場次的黑白版一般場電影票，可領取「夜空海報兌換券」", ticket),
            path(4): detail("「夜空海報」12/20 起開放兌換，請持兌換券至原購票影城", followup, "2026.12.20"),
            path(5): detail(),
        }

        def read(source):
            if source.id == "uch":
                return lambda fetch, today: collect(pages.copy())
            return lambda fetch, today: ([], True)

        with patch("posters.pipeline.load_collector", read), patch("posters.pipeline.utc_now") as now:
            now.return_value = "2026-12-21T01:00:00Z"
            initial = refresh(None, [], set())
            pairs = [e for e in initial["events"] if not e["url"].endswith(path(5))]
            self.assertEqual(len(pairs), 2)
            self.assertTrue(any("10:30" in e["sessions"] for e in pairs))
            self.assertTrue(any("12/20" in e["description"] for e in pairs))
            now.return_value = "2026-12-21T02:00:00Z"
            for missing in (1, 2, 3, 4):
                with self.subTest(missing=missing), patch.dict(pages, {path(missing): None}):
                    updated = refresh(initial, [], set())
                    self.assertEqual(len(updated["events"]), 3)
                    self.assertTrue(all(e in updated["events"] for e in pairs))
                    ordinary, = [e for e in updated["events"] if e["url"].endswith(path(5))]
                    self.assertEqual(ordinary["checkedAt"], now.return_value)
                    state = next(s for s in updated["sources"] if s["id"] == "uch")
                    self.assertEqual(state["status"], "partial")
                    self.assertEqual(state["lastSuccessAt"], initial["generatedAt"])
            recovered = refresh(updated, [], set())
            self.assertEqual(len(recovered["events"]), 3)
            self.assertTrue(all(e["checkedAt"] == now.return_value for e in recovered["events"]))

    def test_no_bag_or_lottery_or_completed_giveaway(self):
        for body in ("電影票可換限定卡，電影海報僅供示意", "買票送海報收納袋", "電影票可抽獎獲得海報",
                     "電影票換杯子", "憑票回收海報袋", "售前介紹<br>注意事項：退票時請交還海報",
                     "電影票不贈海報", BODY + "，海報已全數兌換完畢"):
            with self.subTest(body=body):
                self.assertEqual(single(body), [])

    def test_multi_ticket_not_confused_with_first_week_or_presale(self):
        event, = single("12/8 起開放預售，購買 12/16 起場次的《雲端》電影票，每 2 張票可兌換"
                        "《金色》特殊印刷海報 1 張，預購票可合併計算，首週若仍有餘額可一起領",
                        "《雲端》加碼送特殊印刷海報《金色》")
        self.assertIsNone(event["week"])
        self.assertEqual((event["start"], event["end"]), ("2026-12-16", None))
        self.assertIn("2 張", event["description"])
        self.assertIn("合併", event["description"])
        self.assertIn("金色", event["gift"])
        event, = single("購買 12/20 起《雲端》電影票２張即贈【金色】獨家特典海報１份", "《雲端》獨家特典")
        self.assertIn("2 張", event["description"])

    def test_week_edition_and_sets(self):
        event, = single("購買《雲端》12/30 至 1/2 電影票，即可兌換【夜色海報】1組（1組2款）"
                        "注意事項：本贈品限2D版/IMAX版電影票兌換，其他版本不適用")
        self.assertIn("1 組 2 款", event["description"])
        self.assertIn("IMAX", event["sessions"])
        self.assertEqual((event["start"], event["end"]), ("2026-12-30", "2027-01-02"))
        event, = single("購買電影票即可兌換「天空海報」一張，隨機共 3 款，送完為止")
        self.assertIn("隨機", event["description"])
        self.assertIsNone(event["start"])

    def test_reservation_and_pickup_are_not_screening_periods(self):
        event, = single("預售期間 12/9-12/10；購買 12/11-12/15 《雲端》電影票，"
                        "即可兌換【星空海報】，領取期間：12/18-12/24")
        self.assertEqual((event["start"], event["end"]), ("2026-12-11", "2026-12-15"))
        self.assertIn("12/18", event["description"])
        self.assertIn("12/24", event["description"])
        event, = single("12/20 起開放兌換，原購票影城憑電影票兌換「星空海報」")
        self.assertIsNone(event["start"])
        self.assertIn("12/20", event["description"])

    def test_voucher_followup_keeps_the_actual_screening_date(self):
        original = "《雲端》黑白版預售"
        update = "【兌換公告】《雲端》黑白版入場特典"
        pages = {"news.aspx": listing(row(1, original), row(2, update, "2026.12.20"), row(3)),
                 path(1): detail("12/4 上午 11:00 開放預售，購買 12/11 起場次的《雲端》黑白版一般場電影票，"
                                 "可領取「星空海報兌換券」1 張，領取時間另行公告", original),
                 path(2): detail("「星空海報」12/20 起開放兌換，12/4 起購買《雲端》黑白版電影票"
                                 "已領取兌換券者須持券至原購票影城，逾期作廢", update, "2026.12.20"),
                 path(3): detail()}
        events, complete = collect(pages)
        self.assertTrue(complete)
        self.assertEqual(len(events), 2)
        event, = [item for item in events if "黑白版" in item["sessions"]]
        self.assertEqual((event["start"], event["end"]), ("2026-12-11", None))
        self.assertIn("12/20", event["description"])
        self.assertIn("持券", event["description"])
        self.assertTrue(event["url"].endswith(path(2)))

    def test_same_special_screening_later_notice_adds_time_but_not_sale_hour(self):
        title = "《雲端》十週年 12/21、12/22 特別場"
        body = ("特別場套票 NT$480，附贈「天空」A3 海報與當週海報各 1 張，僅限當天現場購票"
                "，每人限購兩組")
        pages = {"news.aspx": listing(row(1, title), row(2, title + "！", "2026.12.19")),
                 path(1): detail(body, title),
                 path(2): detail(body + "，場次時間｜早上10:00，購票時間｜09:00", title + "！", "2026.12.19")}
        events, ok = collect(pages)
        self.assertTrue(ok)
        event, = events
        self.assertEqual(event["dates"], ["2026-12-21", "2026-12-22"])
        self.assertIn("10:00", event["sessions"])
        self.assertNotIn("09:00", event["sessions"])
        self.assertIn("480", event["description"])
        self.assertIn("套票", event["description"])
        self.assertIn("天空", event["gift"])
        self.assertIsNone(event["week"])
        other, = single("購買特別場套票，就能領到兩款海報各 1 張", "《雲端》12/23 特別場")
        self.assertEqual(other["start"], "2026-12-23")

    def test_direct_purchase_requires_an_explicit_poster(self):
        title = "【雲端2 星光杯 獨家套組】"
        body = "12月12日營業時間起開賣，直購價 $300，額外贈送【星光】海報*1"
        event, = single(body, title)
        self.assertEqual(event["movie"], "雲端2")
        self.assertIn("商品加購限定", event["sessions"])
        self.assertIn("300", event["description"])
        self.assertIn("星光杯", event["description"])
        self.assertIn("12月12日", event["description"])
        self.assertIn("星光", event["gift"])
        self.assertIsNone(event["start"])
        self.assertEqual(single("購買星光杯，加贈卡片", title), [])

    def test_ticket_range_takes_priority_over_opening_and_purchase_times(self):
        event, = single("《雲端》12/11 起開送，購買 12/11 至 12/24 場次電影票即可兌換「海報」乙張"
                        "，開放領取：12/11，早上09:30 起")
        self.assertEqual((event["start"], event["end"]), ("2026-12-11", "2026-12-24"))
        self.assertIn("09:30", event["description"])
        self.assertIsNone(event["sessions"])

    def test_only_pickup_period_has_no_confirmed_screening_range(self):
        event, = single("特典兌換期間｜12/11-12/16，購買電影票可領取「海報」")
        self.assertIsNone(event["start"])
        self.assertEqual(event["end"], "2026-12-16")
        self.assertIn("12/11", event["description"])

    def test_unrelated_shows_or_gifts_not_merged_when_times_differ(self):
        title = "《雲端》12/21 特別場"
        body = "特別場套票附贈「星空海報」，場次時間：上午 "
        events, _ = collect({"news.aspx": listing(row(1, title), row(2, title)),
                             path(1): detail(body + "10:30", title),
                             path(2): detail(body + "11:20", title)})
        self.assertEqual(len(events), 2)
        self.assertEqual({item["sessions"] for item in events}, {"特別場套票，10:30", "特別場套票，11:20"})

    def test_unrelated_promotional_art_and_finished_offers_are_not_gifts(self):
        for body in ("《雲端》官方海報，購票贈小卡", "公開角色海報，憑電影票可兌換爆米花",
                     "購票時可兌換海報保護袋", BODY + "，已全數發送完畢"):
            with self.subTest(body=body):
                self.assertEqual(single(body), [])

    def test_unmarked_and_conflicting_terms_do_not_invent_limits(self):
        event, = single("指定電影票兌換「星海海報」，每張電影票可兌換 2 份")
        self.assertNotIn("1 份", event["description"])
        self.assertIn("2 份", event["description"])
        event, = single("特別場套票附贈「波浪」海報與當週海報各 1 張", "《雲端》12/21 特別場")
        self.assertNotIn("A3", event["gift"])

    def test_individual_coupons_are_not_deduplicated_without_a_followup(self):
        title = "《雲端》黑白版預售"
        body = "購買《雲端》黑白版一般場電影票，可領取「星空海報兌換券」1 張"
        events, _ = collect({"news.aspx": listing(row(1, title), row(2, title)),
                             path(1): detail("12/11 至 12/16 " + body, title),
                             path(2): detail("12/19 至 12/22 " + body, title)})
        self.assertEqual({e["start"] for e in events}, {"2026-12-11", "2026-12-19"})

    def test_explicit_special_show_is_not_assigned_to_the_other_venue(self):
        title = "《雲端》第十週年 12/21 特別場"
        body = "購買特別場套票，就能領取「雲朵海報」，活動影城｜環球中華影城 場次時間｜10:30"
        self.assertEqual(single(body, title, "chiayi"), [])
        event, = single(body, title)
        self.assertIsNone(event["week"])
        self.assertIn("10:30", event["sessions"])
