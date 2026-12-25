"""影城對外公告的最小結構，不保留整篇原文"""

import unittest
from datetime import date

from posters.sources import ambassador, miramar, miranew, sk, venice, vieshow
from posters.sources.offers import announcement, period, week_number


TODAY = date(2026, 12, 21)


class Fixture:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if url not in self.pages:
            raise AssertionError(f"意外連線 {url}")
        if self.pages[url] is None:
            raise RuntimeError("讀取失敗")
        return self.pages[url]


class CalendarTests(unittest.TestCase):
    def test_period_and_distinct_days(self):
        self.assertEqual(period("12/28（一）－1/3（日）", TODAY),
                         ("2026-12-28", "2027-01-03", []))
        self.assertEqual(period("放映日期：１２／２６(六)", TODAY),
                         ("2026-12-26", "2026-12-26", []))
        self.assertEqual(period("活動日期：12/25(五)、12/27(日)、2027/01/01(五)", TODAY),
                         ("2026-12-25", "2027-01-01", ["2026-12-25", "2026-12-27", "2027-01-01"]))
        self.assertEqual(period("12月16日起", TODAY), ("2026-12-16", None, []))
        self.assertEqual(period("發佈日期：2026-12-16", TODAY), (None, None, []))
        self.assertEqual(period("12/23 開賣，12/26(六) 09:00 開放領取", TODAY),
                         (None, None, []))
        with self.assertRaises(ValueError):
            period("2026/02/30 - 2026/03/01", TODAY)

    def test_week(self):
        for raw, expected in (("首週", 1), ("第二周", 2), ("第７週", 7), ("第十二週", 12),
                              ("第 21 週", 21), ("限週末", None), ("每周特典", None)):
            with self.subTest(label=raw):
                self.assertEqual(week_number(raw), expected)


class WordingTests(unittest.TestCase):
    def test_quoted_design_keeps_the_poster_size_and_edition(self):
        for body, gift in (
            ("購票贈「星空款」Ａ３ 海報", "星空款 A3 海報"),
            ("購票即贈 A2【黃昏版】工藝海報", "A2 黃昏版 工藝海報"),
            ("贈「星空款」A3海報及「滿月款」A3海報", "星空款 A3海報、滿月款 A3海報"),
            ("贈「星空款 A3 原文海報」", "星空款 A3 原文海報"),
        ):
            with self.subTest(body=body):
                item = announcement("sk-1", sk.INDEX, "《天光》首週特典", body, TODAY)
                self.assertEqual(item["gift"], gift)

    def test_unrelated_labels_are_not_poster_names(self):
        for body in (
            "購票贈【天光劇場版】A3 海報",
            "購票贈「星空款」明信片及 A3 海報",
            "限「星空特別場」A3 海報兌換",
            "購票贈 A3 海報。另有「星空款」海報供欣賞",
            "購票贈「星空款」海報袋與 A3 海報",
        ):
            with self.subTest(body=body):
                item = announcement("sk-1", sk.INDEX, "《天光劇場版》首週特典", body, TODAY)
                self.assertEqual(item["gift"], "A3 海報")

    def test_other_terms_do_not_contradict_gift(self):
        event = announcement("sk-1", sk.INDEX, "《天光》首週特典",
                             "購票一張即可獲得A3海報，數量有限，不提供保留服務", TODAY)
        self.assertIn("A3", event["gift"])
        self.assertIsNone(announcement("sk-1", sk.INDEX, "《天光》購票禮",
                                       "贈送明信片一張，現場另有電影海報展示", TODAY))

    def test_sales_period_is_not_a_screening(self):
        self.assertEqual(period("開賣日期：12/01-12/02，活動日期：12/20", TODAY),
                         ("2026-12-20", "2026-12-20", []))
        self.assertEqual(period("活動日期：12/18～12/22，兌換12/25-1/10", TODAY),
                         ("2026-12-18", "2026-12-22", []))
        self.assertEqual(period("活動日期：12/18起", TODAY), ("2026-12-18", None, []))
        self.assertEqual(period("限領取 12/15(二) 開放兌換", TODAY), (None, None, []))

    def test_activity_must_not_inherit_sales_window(self):
        self.assertEqual(period("售票期間：12/20–12/22，限12/26 19:00場次", TODAY),
                         ("2026-12-26", "2026-12-26", []))
        self.assertEqual(period("售票期間：12/20–12/22，場次見官網", TODAY),
                         (None, None, []))
        self.assertEqual(period("活動日期：12/22、12/24–12/26", TODAY),
                         ("2026-12-22", "2026-12-26",
                          ["2026-12-22", "2026-12-24", "2026-12-25", "2026-12-26"]))
        self.assertEqual(period("放映日：12/31、1/2～1/3", TODAY),
                         ("2026-12-31", "2027-01-03", ["2026-12-31", "2027-01-02", "2027-01-03"]))
        self.assertEqual(period("活動日期：12/20、22、25", TODAY), (None, None, []))

    def test_adjacent_unrelated_poster(self):
        for text in ("贈送卡片，電影海報供欣賞", "贈送卡片，請看電影海報", "特典卡一組，電影海報現場展示"):
            with self.subTest(text=text):
                self.assertIsNone(announcement("sk-1", sk.INDEX, "《晚風》購票禮", text, TODAY))

    def test_poster_must_belong_to_the_gift(self):
        self.assertIsNone(announcement("sk-1", sk.INDEX, "《山》首週特典",
                                       "贈送卡片。電影海報供欣賞", TODAY))
        self.assertIsNone(announcement("sk-1", sk.INDEX, "《山》海報",
                                       "買票贈送卡片", TODAY))

    def test_rejects_unclear_and_inverted_range(self):
        with self.assertRaises(ValueError):
            period("12/30-12/25", TODAY)
        self.assertIsNone(announcement("sk-1", sk.INDEX, "《小雨》限量購票特典",
                                       "現場不贈送海報，僅贈卡片", TODAY))


class OfficialPages(unittest.TestCase):
    def test_vieshow_weeks_and_rejections(self):
        url = "https://www.vscinemas.com.tw/event/detail.aspx?id=50"
        pages = {
            vieshow.INDEX: '<h1>電影活動</h1><a href="detail.aspx?id=50">《卡車》特典</a>'
                           '<a href="https://elsewhere.invalid/event/detail.aspx?id=51">其他</a>'
                           '<a href="index.aspx?p=2">2</a>',
            vieshow.INDEX + "?p=2": '<h1>電影活動</h1><a href="detail.aspx?id=51">《花》抽獎</a>',
            url: '<img alt="《卡車》特典" src="https://www.unicornpopcorn.com.tw/a.jpg">'
                 '<h1>《卡車》每周特典</h1>開始日期：2026/12/04 截止日期：2026/12/24'
                 ' 活動地點：甲館、乙館 活動辦法：'
                 '【第５週】凡購買𝟭𝟮/𝟬𝟰-𝟭𝟮/𝟭𝟬《卡車》數位𝟮𝗗場次電影票1張，即可獲得「夜光海報」。'
                 '【第６週】12/11-12/17 贈明信片'
                 '【第７週】凡購買12/18-12/26電影票一張，贈「A3限定海報」。'
                 '<h4>注意事項：</h4>過期海報無法更換',
            url[:-1] + "1": "<h1>《花》抽獎</h1>活動辦法：購買電影票贈原著小說",
        }
        events, ok = vieshow.collect(Fixture(pages), TODAY)
        self.assertTrue(ok)
        self.assertEqual([e["id"] for e in events], ["vieshow-50-w5", "vieshow-50-w7"])
        self.assertEqual(events[1]["end"], "2026-12-26")
        self.assertIn("12/24", events[1]["description"])
        self.assertEqual(events[0]["week"], 5)
        self.assertEqual(events[0]["venues"], ["甲館", "乙館"])
        self.assertIn("2D", events[0]["sessions"])
        self.assertEqual(events[0]["imageKind"], "announcement")

    def test_multiple_formats_in_one_week_use_independent_show_dates(self):
        page = ("<h1>《海風》每週特典</h1>開始日期：2026/12/04 截止日期：2026/12/24 "
                "活動地點：甲館、乙館 活動辦法：〖第５週〗"
                "凡購買12/04-12/10之《海風》數位2D場次電影票1張，贈「夜光海報」。"
                "12/04 開放領取，送完為止。"
                "凡購買12/04起之《海風》 IMAX版本電影票 1 張，贈「立體海報」。"
                "12/11(五)開放領取，送完為止。"
                "〖第６週〗凡購買12/11-12/17之《海風》數位2D電影票1張，贈「角色海報」。"
                "注意事項：黑白版及特別場不適用")
        events = vieshow._detail(page, vieshow.DETAIL + "15", "15", TODAY)
        self.assertEqual(len(events), 3)
        plain, imax, next_week = events
        self.assertEqual([e["id"] for e in events], ["vieshow-15-w5", "vieshow-15-w5-imax", "vieshow-15-w6"])
        self.assertEqual((plain["end"], plain["gift"]), ("2026-12-10", "夜光海報"))
        self.assertNotIn("IMAX", plain["sessions"])
        self.assertEqual((imax["week"], imax["start"], imax["end"]), (5, "2026-12-04", None))
        self.assertEqual(imax["gift"], "立體海報")
        self.assertIn("IMAX", imax["sessions"])
        self.assertNotIn("2D", imax["sessions"])
        self.assertEqual(imax["venues"], [])
        self.assertIn("12/11", imax["description"])
        self.assertEqual(next_week["start"], "2026-12-11")

    def test_ticket_eligibility_not_cut_short_by_announcement_header(self):
        page = ("<h1>《海風 黑白版》特典</h1>開始日期：2026/12/11 截止日期：2026/12/14 "
                "活動地點：甲館、乙館 活動辦法：凡購買12/11(五)起之《海風 黑白版》"
                "數位2D場次電影票1張，即可獲得特殊工藝海報。12/11開放領取兌換券。"
                "(特典兌換期間：2026/12/18-2027/01/17)")
        event, = vieshow._detail(page, vieshow.DETAIL + "45", "45", TODAY)
        self.assertEqual((event["start"], event["end"]), ("2026-12-11", None))
        self.assertIn("2027/01/17", event["description"])
        self.assertEqual(event["venues"], ["甲館", "乙館"])

    def test_vieshow_branch_split_and_failure(self):
        snippet = ('<h1>《南極》INFINITY VISION特別場</h1>'
                   '開始日期：2026/12/25 截止日期：2027/01/01 活動地點：甲、乙、丙 活動辦法：'
                   '售票時間 12/20 起<br>活動日期：2026/12/25(五)、12/27(日)、2027/1/1(五)<br>'
                   '活動影城：<br>✅ IV 4DX 3D特別場：甲、丙<br>✅ IV TITAN特別場：乙<br>'
                   '單人套票：1組 A3角色海報組(共2款)')
        events, ok = vieshow.collect(Fixture({
            vieshow.INDEX: '<a href="detail.aspx?id=90">內容</a><a href="detail.aspx?id=91">內容</a>',
            'https://www.vscinemas.com.tw/event/detail.aspx?id=90': snippet,
            'https://www.vscinemas.com.tw/event/detail.aspx?id=91': None}), TODAY)
        self.assertFalse(ok)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["venues"], ["甲", "丙"])
        self.assertEqual(events[1]["venues"], ["乙"])
        self.assertEqual(events[0]["dates"], ["2026-12-25", "2026-12-27", "2027-01-01"])
        self.assertNotEqual(events[0]["id"], events[1]["id"])

    def test_same_week_versions_are_distinct_and_order_independent(self):
        rows = ["【第七週】12/18-12/26 觀賞2D場次贈海報", "【第七週】12/18-12/26 IMAX 場次加贈海報"]
        def collect(parts):
            events, ok = vieshow.collect(Fixture({
                vieshow.INDEX: '<a href="detail.aspx?id=90">內容</a>',
                vieshow.DETAIL + "90": "<h1>《山》特典</h1>活動辦法：" + "".join(parts)}), TODAY)
            self.assertTrue(ok)
            self.assertEqual(len(events), 2)
            return {e["id"]: e["sessions"] for e in events}
        first = collect(rows)
        self.assertEqual(len(first), 2)
        self.assertEqual(collect(rows[::-1]), first)

    def test_cinema_and_date_pairs_are_separate(self):
        items, ok = sk.collect(Fixture({sk.INDEX:
            '<div data-bs-target="#newsModal-3">《晴天》特別場</div>'
            '<div id="newsModal-3"><div class="modal-body">'
            '活動日期：12/22 甲館 19:00、12/25 乙館 20:00，購票贈海報</div></div>'}), TODAY)
        self.assertTrue(ok)
        self.assertEqual([(e["venues"], e["start"], e["end"]) for e in items], [
            (["甲館"], "2026-12-22", "2026-12-22"), (["乙館"], "2026-12-25", "2026-12-25")])
        self.assertIn("19:00", items[0]["sessions"])
        self.assertNotIn("乙館", items[0]["description"])
        self.assertNotEqual(items[0]["id"], items[1]["id"])

    def test_adjacent_venue_time(self):
        for body in ("12/22 甲館19:00、12/25 乙館20:00", "12/22甲館19:00、12/25乙館20:00"):
            with self.subTest(body=body):
                items, ok = sk.collect(Fixture({sk.INDEX:
                    '<div data-bs-target="#newsModal-3">《晴天》特別場</div>'
                    f'<div id="newsModal-3"><div class="modal-body">{body}，購票贈海報</div></div>'}), TODAY)
                self.assertTrue(ok)
                self.assertEqual([(e["venues"], e["start"]) for e in items],
                                 [(["甲館"], "2026-12-22"), (["乙館"], "2026-12-25")])

    def test_venice_reads_more_than_four_pages(self):
        pages = {}
        for i in range(1, 6):
            link = f'<a href="news-view.php?sn={i}">《花》特典</a>'
            if i < 5:
                link += f'<a href="news.php?PID=2&page={i+1}">{i+1}</a>'
            pages[venice.INDEX + (f"&page={i}" if i > 1 else "")] = link
            pages[venice.DETAIL + str(i)] = "<h3>《花》特典</h3>發佈日期：2026-12-20 購買電影票贈海報"
        items, ok = venice.collect(Fixture(pages), TODAY)
        self.assertTrue(ok)
        self.assertEqual(len(items), 5)

    def test_venice_detail(self):
        detail = "https://www.venice-cinemas.com.tw/news-view.php?sn=51"
        events, ok = venice.collect(Fixture({
            venice.INDEX: '<a href="news-view.php?sn=51">《太陽》第二週特典活動</a>'
                          '<a href="news-view.php?sn=51"><img src="/news/51.jpg"></a>',
            detail: '<h3>《太陽》 第二週特典活動</h3>發佈日期：2026-12-17'
                    '<p>凡購買12/18（五）－12/24（四）《太陽》2D場次電影票1張，即可獲得A3海報乙張。</p>'
                    '<p>兌換方式：持紙本票根到3樓服務台領取</p>'}), TODAY)
        self.assertTrue(ok)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["week"], 2)
        self.assertEqual(events[0]["start"], "2026-12-18")
        self.assertEqual(events[0]["end"], "2026-12-24")
        self.assertIn("2D", events[0]["sessions"])
        self.assertIn("票根", events[0]["description"])
        self.assertEqual(events[0]["url"], detail)

    def test_ambassador(self):
        url = 'https://www.ambassador.com.tw/home/EventContent?ID=5'
        fetch = Fixture({
            ambassador.INDEX: '<a href="/home/EventContent?ID=5"><h6>【夏天】購票贈品</h6></a>',
            ambassador.NEWS: '<a href="/home/NewsContent?ID=6"><h6>【夏天】得獎名單</h6></a>',
            url: '<div class="article-content"><img src="/Uploads/5/a.jpg"><h3>【夏天】購票贈品</h3>'
                 '<p class="date">2026/12/01 ~ 2026/12/31 發佈</p>'
                 '<div class="text">12/21-12/28 購票二張贈限定海報一張</div></div>'})
        events, ok = ambassador.collect(fetch, TODAY)
        self.assertTrue(ok)
        self.assertEqual(events[0]["movie"], "夏天")
        self.assertEqual(events[0]["start"], "2026-12-21")
        self.assertEqual(events[0]["image"], "https://www.ambassador.com.tw/Uploads/5/a.jpg")
        self.assertNotIn("得獎", events[0]["description"])

    def test_sk_drops_private_image(self):
        events, ok = sk.collect(Fixture({sk.INDEX:
            '<div data-bs-target="#newsModal-912"><img src="http://192.168.0.1/a.jpg">'
            '<div>《夏天》首週贈海報</div></div>'
            '<div class="modal" id="newsModal-912"><div class="modal-body">'
            '<p>12/21 至 12/23 購買兩張票送海報一張</p></div></div>'}), TODAY)
        self.assertTrue(ok)
        self.assertIsNone(events[0]["image"])
        self.assertEqual(events[0]["week"], 1)

    def test_miramar_does_not_use_publication_date_as_event(self):
        events, ok = miramar.collect(Fixture({miramar.INDEX:
            '<li><a class="img" id="a2-2b" href="/MiramarRes/test.jpg" data-fancybox="images">'
            '<img src="/MiramarRes/preview.jpg"></a><div class="title">《下雨》特別場購票贈海報</div>'
            '<span class="date">2026-12-19</span></li>'}), TODAY)
        self.assertTrue(ok)
        self.assertIsNone(events[0]["start"])
        self.assertIn("a2-2b", events[0]["url"])
        self.assertEqual(events[0]["imageKind"], "announcement")

    def test_miranew_restricted_path(self):
        url = "https://www.miranewcinemas.com/News/Detail?id=10&type=1"
        listing = """<div class="content_contain" onclick="go_page('/News/Detail?id=10&type=1');">
                     <div class="title">《海風》首週購票禮</div></div>"""
        events, ok = miranew.collect(Fixture({miranew.INDEX: listing, url:
            '<div id="rwd_news_content"><img src="/banner.jpg">12/21-12/23 購票贈海報乙張</div>'}), TODAY)
        self.assertTrue(ok)
        self.assertEqual(events[0]["movie"], "海風")
        self.assertEqual(events[0]["image"], "https://www.miranewcinemas.com/banner.jpg")

    def test_miranew_poster_event_with_conditions_only_in_image(self):
        def read(title, content):
            listing = ("""<div class="content_contain" onclick="go_page('/News/Detail?id=788&type=1');">"""
                       f'<div class="title">{title}</div></div>')
            url = "https://www.miranewcinemas.com/News/Detail?id=788&type=1"
            return miranew.collect(Fixture({
                miranew.INDEX: listing, url: f'<div id="rwd_news_content">{content}</div>'}), TODAY)

        (event,), ok = read("【復仇者聯盟：末日崛起】獨家海報活動", '<img src="/a.jpg">')
        self.assertTrue(ok)
        self.assertEqual((event["movie"], event["gift"]), ("復仇者聯盟:末日崛起", "電影海報"))
        self.assertIn("詳見公告圖片", event["description"])
        for title, content in (("【沙丘】獨家海報活動", ""), ("會員紅利兌換", '<img src="/a.jpg">'),
                               ("【沙丘】獨家海報活動", '<img src="/a.jpg">本活動不贈送海報')):
            with self.subTest(title=title, content=content):
                self.assertEqual(read(title, content), ([], True))

    def test_non_gifts_and_layout_drift(self):
        pages = {
            sk.INDEX: '<div data-bs-target="#newsModal-912">《夏天》海報設計</div>'
                      '<div class="modal" id="newsModal-912"><div class="modal-body">'
                      '展示主視覺海報，本場次不贈海報</div></div>'}
        self.assertEqual(sk.collect(Fixture(pages), TODAY), ([], True))
        for adapter in (vieshow, venice, ambassador, sk, miramar, miranew):
            with self.subTest(source=adapter.__name__), self.assertRaises(ValueError):
                adapter.collect(lambda url: "<html>維修中</html>", TODAY)
