"""百老匯公開列表與詳情的最小樣本，圖片文字不等於可機讀欄位"""

from datetime import date
import json
import unittest
from unittest.mock import patch

from posters.registry import SOURCES
from posters.sources import broadway
from posters.validation import validate_event


TODAY = date(2026, 12, 21)
SITE = "https://www.broadway-cineplex.com.tw/"
LIST = SITE + "News/GetSPNews"
DETAIL = SITE + "News/GetNewsInfo/"
ART = SITE + "img_web/news/20261214000000.png"
BODY = """<p>凡購買 指定時間 場次電影票１張</p>
<p>即可兌換<span>「夜色 A3海報 </span>」１組。（１組２款）</p>
<p>＊１２／１８ 開放兌換，每人限兌換四組，數 量有限，送完為止。</p>
<p>注意事項：團劃/包廳、影城免費兌換券、影城特殊活動票券恕不適用本活動。</p>"""


def listing(*ids):
    return json.dumps({"status": True, "newsdata": [
        {f"object{i}": {"newsID": sid} for i, sid in enumerate(ids, 1)}
    ] if ids else []})


def detail(sid=41, **values):
    data = {"NewsID": sid, "Title": " 〔特典〕《夜空》W5", "ReleaseDate": "2026-12-17",
            "Description": BODY, "Img2": ART}
    return json.dumps({"Success": True, "Data": {**data, **values}})


def run(*replies):
    index = {DETAIL + str(41 + i): reply for i, reply in enumerate(replies)}
    pages = {LIST: listing(*range(41, 41 + len(replies))), **index}
    return broadway.collect(pages.__getitem__, TODAY)


class BroadwayTests(unittest.TestCase):
    def test_named_poster_screening_and_exchange_are_separate(self):
        rows, complete = run(detail())
        self.assertTrue(complete)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(SOURCES["broadway"].url, SITE + "news.html")
        self.assertEqual(row["url"], SITE + "news-info.html?sid=41")
        self.assertEqual((row["id"], row["movie"], row["gift"], row["week"]),
                         ("broadway-41", "夜空", "夜色 A3海報", 5))
        self.assertEqual((row["image"], row["imageKind"]), (ART, "announcement"))
        self.assertEqual((row["start"], row["end"], row["dates"]), (None, None, []))
        self.assertIn("指定時間場次", row["sessions"])
        for fact in ("12/18", "開放兌換", "1 組 2 款", "四組", "包廳", "不適用"):
            self.assertIn(fact, row["description"])
        validate_event(dict(row, source="broadway", checkedAt="2026-12-21T10:00:00Z", origin="automatic"))

    def test_week_range_and_explicit_screening_dates(self):
        body = BODY.replace("指定時間", "12/28（一）至1/3（日）")
        rows, _ = run(detail(Title="〔特典〕《夜空》W3-4", Description=body))
        self.assertEqual((rows[0]["start"], rows[0]["end"]), ("2026-12-28", "2027-01-03"))
        self.assertIsNone(rows[0]["week"])
        self.assertIn("第 3 至 4 週", rows[0]["sessions"])

    def test_empty_list_or_non_poster_is_a_success(self):
        self.assertEqual(run(), ([], True))
        self.assertEqual(run(detail(Description=BODY.replace("海報", "小卡") + "海報以實物為準")),
                         ([], True))
        for note in ("海報已全數送完", "已贈完", "已兌換完畢", "本場不贈送海報", "贈品已全數贈送完畢"):
            with self.subTest(note=note):
                self.assertEqual(run(detail(Description=note + BODY)), ([], True))
        self.assertEqual(run(detail(Title="〔已送完〕《夜空》")), ([], True))

    def test_image_url_is_optional_and_never_a_fetch_target(self):
        for unsafe in ("https://www.spot-hs.org.tw/b.jpg", "http://127.0.0.1/p.jpg",
                       "javascript:alert(1)", None):
            rows, ok = run(detail(Img2=unsafe))
            self.assertTrue(ok)
            self.assertEqual((rows[0]["image"], rows[0]["imageKind"]), (None, None))

    def test_bad_details_or_mismatched_ids_do_not_erase_previous(self):
        for bad in ("<h1>暫停服務</h1>", '{"Success":false}', detail(17), detail(Description=None),
                    detail(Description="<p></p>"), detail(ReleaseDate="2026-02-30"),
                    detail(Description="<p>服務維護中</p>"), detail(Description=BODY + BODY),
                    detail(Description=BODY.replace("即可兌換", "即獲"))):
            with self.subTest(bad=bad[:60]):
                with self.assertRaises(ValueError):
                    run(bad)
                rows, ok = run(bad, detail(42))
                self.assertFalse(ok)
                self.assertEqual([e["id"] for e in rows], ["broadway-42"])

    def test_list_requires_success_and_positive_unique_numeric_ids(self):
        for bad in ("{}", "[]", '{"status":false,"newsdata":[]}', '{"status":true,"newsdata":[{}]}',
                    listing("../"), listing(True), listing(-1), listing(41, 41), listing(0)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    broadway.collect({LIST: bad}.__getitem__, TODAY)
        rows, complete = broadway.collect({LIST: listing(41, 0, 0), DETAIL + "41": detail()}.__getitem__, TODAY)
        self.assertTrue(complete)
        self.assertEqual(len(rows), 1)

    def test_image_facts_require_unchanged_title_text_date_and_art(self):
        digest = broadway.fingerprint(json.loads(detail())["Data"])
        sample = (digest, "2026-12-18", "2026-12-24", 5, "限 2D 一般場")
        with patch.dict(broadway.IMAGE_FACTS, {41: sample}):
            rows, ok = run(detail())
            self.assertTrue(ok)
            self.assertEqual((rows[0]["start"], rows[0]["end"], rows[0]["sessions"]),
                             ("2026-12-18", "2026-12-24", "限 2D 一般場"))
            self.assertIn("2026/12/21 人工核對", rows[0]["description"])
            for modified in (dict(Title="《新夜空》"), dict(Img2=SITE+"img_web/news/new.jpg"),
                             dict(Description=BODY.replace("夜色", "海邊")),
                             dict(Description=BODY.replace("四組", "兩組")),
                             dict(ReleaseDate="2026-12-19")):
                with self.subTest(modified=next(iter(modified))):
                    rows, _ = run(detail(**modified))
                    self.assertIsNone(rows[0]["start"])
                    self.assertIsNone(rows[0]["end"])
                    self.assertNotIn("人工核對", rows[0]["description"])
                    self.assertNotIn("2D", rows[0]["sessions"])
            self.assertEqual(run(detail(Description=BODY + "已全數送完")), ([], True))

    def test_early_exchange_and_lottery_are_not_redeemable_dates_or_posters(self):
        rows, _ = run(detail(Description="12/16 起開放兌換，" + BODY))
        self.assertIsNone(rows[0]["start"])
        self.assertIsNone(rows[0]["end"])
        self.assertEqual(run(detail(Description=BODY.replace("即可兌換", "抽獎中獎後即可兌換"))),
                         ([], True))
