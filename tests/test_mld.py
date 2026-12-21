"""台鋁活動列表及明細的最小離線樣本"""

from datetime import date
import unittest

from posters.sources import mld
from posters.validation import validate_event

TODAY = date(2027, 1, 3)
BASE = "https://mldcinema.com.tw/"
INDEX = BASE + "topicList.php"
DETAIL = BASE + "eventContent.php?MN="
MORE = BASE + "GetTopicMore.php?ToPage="
TITLE = "星河：新章 月光款海報"
BODY = ("《星河：新章》特典<br>12/18(五)-12/24(四)期間購買1張《星河：新章》電影票<br>"
        "贈【月光款海報】乙組<br>數量有限，送完為止")


def tile(number, title=TITLE):
    return (f'<div class="grid item"><div class="photo"><a href="eventContent.php?MN={number}">'
            '<img src="/images/368220.gif"></a></div>'
            f'<div class="title"><a>{title}</a></div></div>')


def index(*tiles, pages=1):
    return (f"<script>var PageCount = '{pages}'</script>"
            f'<span id="eventContent">{"".join(tiles)}</span>')


def detail(body=BODY, *, title=TITLE, header="2026.12.18 ~ 2026.12.24",
           image="/Upload/CMA/Act/301.jpg", notes=""):
    return (f'<div class="slides-container"><img src="{image}"></div>'
            f'<div id="eventConBox"><div class="date">日期：{header}</div>'
            f'<h3 class="titlehd">{title}</h3><p>{body}<br>注意事項<br>{notes}</p></div>')


def read(pages):
    def fetch(url):
        result = pages.pop(url)
        if result is None:
            raise RuntimeError("模擬讀取失敗")
        return result

    return mld.collect(fetch, TODAY)


class MldTests(unittest.TestCase):
    def test_poster_conditions_dates_and_announcement_instead_of_spacer(self):
        notes = "・電影交換券、電影預售票適用本活動<br>・包廳、影城免費兌換券恕不適用本活動"
        events, complete = read({INDEX: index(tile(10)), DETAIL + "10": detail(notes=notes)})
        self.assertTrue(complete)
        event, = events
        validate_event(dict(event, source="mld", origin="automatic", checkedAt="2027-01-03T00:00:00Z"))
        self.assertEqual(event["id"], "mld-10")
        self.assertEqual(event["url"], DETAIL + "10")
        self.assertEqual(event["movie"], "星河：新章")
        self.assertEqual(event["gift"], "月光款海報")
        self.assertEqual(event["venues"], ["MLD 台鋁影城"])
        self.assertEqual(event["image"], BASE + "Upload/CMA/Act/301.jpg")
        self.assertEqual(event["imageKind"], "announcement")
        self.assertEqual((event["start"], event["end"]), ("2026-12-18", "2026-12-24"))
        self.assertIsNone(event["week"])
        for term in ("1張", "1組", "送完為止", "電影預售票", "免費兌換券", "不適用"):
            self.assertIn(term, event["description"])

    def test_start_only_and_explicit_week(self):
        body = "《星河：新章》第二週特典<br>12/18(五)起購買1張電影票，贈【月光款海報】乙張"
        events, ok = read({INDEX: index(tile(11)), DETAIL + "11": detail(body, header="2026.12.18")})
        self.assertTrue(ok)
        self.assertEqual((events[0]["week"], events[0]["start"], events[0]["end"]),
                         (2, "2026-12-18", None))

    def test_specific_dates_cross_year_and_do_not_depend_on_run_year(self):
        body = "《星河：新章》活動日期：12/31、1/2 19:00 特別場購票贈【月光款海報】"
        row = detail(body, header="2025.12.31 ~ 2026.01.02")
        events, _ = read({INDEX: index(tile(1)), DETAIL + "1": row})
        self.assertEqual(events[0]["dates"], ["2025-12-31", "2026-01-02"])
        self.assertIn("19:00", events[0]["sessions"])

    def test_non_poster_and_refund_boilerplate_do_not_become_gifts(self):
        title = "星河 貼紙"
        body = "《星河》特典<br>購買電影票贈【貼紙】乙張"
        notes = "・退票時必須歸還贈品海報"
        self.assertEqual(read({INDEX: index(tile(1, title)),
                               DETAIL + "1": detail(body, title=title, notes=notes)}), ([], True))

    def test_negative_and_sold_out_are_not_available(self):
        for body in ("《星河》購票不贈送【月光款海報】", BODY + "<br>海報已全數送完",
                     BODY + "<br>本活動已結束", "《星河》購票贈【卡片】，海報展示",
                     "《星河》抽獎贈【月光款海報】"):
            with self.subTest(body=body):
                self.assertEqual(read({INDEX: index(tile(1)), DETAIL + "1": detail(body)}), ([], True))

    def test_unsafe_or_placeholder_image_does_not_remove_event(self):
        for image in ("/images/368220.gif", "javascript:alert(1)", "//other.invalid/a.jpg",
                      "/Upload/CMA/Act/../../images/test.jpg", "https://skcit.skcinemas.com/a.jpg"):
            with self.subTest(image=image):
                rows, _ = read({INDEX: index(tile(8)), DETAIL + "8": detail(image=image)})
                self.assertIsNone(rows[0]["image"])
                self.assertIsNone(rows[0]["imageKind"])

    def test_pagination_de_duplicates_by_official_id_and_keeps_valid_partial_detail(self):
        pages = {INDEX: index(tile(3), tile(5), pages=2), MORE + "2": tile(3) + tile(6),
                 DETAIL + "3": detail(), DETAIL + "5": None, DETAIL + "6": detail()}
        rows, ok = read(pages)
        self.assertFalse(ok)
        self.assertEqual([row["id"] for row in rows], ["mld-3", "mld-6"])
        self.assertFalse(pages)

    def test_broken_more_page_keeps_first_page_without_reporting_completion(self):
        rows, ok = read({INDEX: index(tile(3), pages=2), MORE + "2": "維護中", DETAIL + "3": detail()})
        self.assertFalse(ok)
        self.assertEqual([row["id"] for row in rows], ["mld-3"])

    def test_malformed_pages_and_non_official_links_do_not_confirm_empty_list(self):
        for page in ("維護中", index(), index(tile(1), pages=999),
                     index(tile("1&x=2")), index(tile(1)).replace("eventContent.php", "//example.invalid"),
                     index(tile(1)).replace("PageCount", "other")):
            with self.subTest(page=page), self.assertRaises(ValueError):
                read({INDEX: page})

    def test_incomplete_or_ambiguous_details_fail_closed(self):
        for page in ("維護中", detail(title="已重新導向"),
                     detail(header="2026.02.30"), detail(header="2026.12.25 ~ 2026.12.01"),
                     detail(body=""), detail(body="《星河》贈【海報】<br>《夏日》贈【海報】"),
                     detail(body="《星河》首週購票贈【海報】<br>第二週購票贈【另一款海報】")):
            with self.subTest(page=page), self.assertRaises(ValueError):
                read({INDEX: index(tile(7)), DETAIL + "7": page})

    def test_repeated_next_page_is_not_a_complete_list(self):
        rows, ok = read({INDEX: index(tile(3), pages=2), MORE + "2": tile(3), DETAIL + "3": detail()})
        self.assertFalse(ok)
        self.assertEqual([row["id"] for row in rows], ["mld-3"])

    def test_explicit_header_range_can_fill_undated_text_but_not_override_it(self):
        row = detail("《星河：新章》購票贈【月光款海報】", header="2026.1.2 ~ 2026.1.5")
        events, _ = read({INDEX: index(tile(1)), DETAIL + "1": row})
        self.assertEqual((events[0]["start"], events[0]["end"]), ("2026-01-02", "2026-01-05"))

    def test_purchase_summary_retains_restrictions(self):
        body = BODY.replace("期間購買", "期間僅限週末場次購買").replace("乙組", "乙組，每人限換兩組")
        events, _ = read({INDEX: index(tile(2)), DETAIL + "2": detail(body)})
        self.assertIn("僅限週末場次", events[0]["description"])
        self.assertIn("每人限換兩組", events[0]["description"])

    def test_conditional_or_inconsistent_poster_information_is_not_a_positive_match(self):
        for body in ("《星河：新章》購票贈品請見活動海報", "《星河：新章》購票贈【貼紙】乙張，請另見海報"):
            with self.subTest(body=body):
                self.assertEqual(read({INDEX: index(tile(1)), DETAIL + "1": detail(body)}), ([], True))
        for page in (detail(body="《錯誤片名》購票贈【月光款海報】"),
                     detail(header="2026.12.18 ~ 維護中"),
                     detail(body="《星河：新章》12/18起購票贈【雪海報】<br>12/25起購票贈【月光款海報】")):
            with self.subTest(page=page), self.assertRaises(ValueError):
                read({INDEX: index(tile(1)), DETAIL + "1": page})

    def test_unreadable_offer_is_not_a_confirmed_empty_source(self):
        for body in ("維護中", "活動詳情請見下圖", "請稍候", "《星河：新章》贈品活動，詳情見圖"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                read({INDEX: index(tile(3)), DETAIL + "3": detail(body)})

    def test_sold_out_notice_in_notes_and_chance_draw_are_excluded(self):
        for page in (detail(notes="海報已全數贈送完畢"), detail(notes="贈品已兌換一空"),
                     detail(body="《星河：新章》有機會抽中加贈【月光款海報】")):
            with self.subTest(page=page):
                self.assertEqual(read({INDEX: index(tile(3)), DETAIL + "3": page}), ([], True))
