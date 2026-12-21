import unittest
from datetime import date
from unittest.mock import patch

from posters.registry import SOURCES
from posters.sources import taipei


INDEX = SOURCES["taipei"].url
FIRST = "images/2026_12_new14.jpg"
SECOND = "images/2026_12_new16.jpg"
IMAGES = {("海報電影", INDEX.removesuffix("news.html") + img) for img in [FIRST, SECOND]}
SAMPLE = f"""
<table><tr><td><a id="gift"></a></td></tr>
<tr><td><img src="images/BONUS_bar.png"></td></tr>
<tr><td><span class="newsfb-y">●《海報電影》 加贈獨家特典!!!</span></td></tr>
<tr><td><img src="{FIRST}"><br><img src="{SECOND}"></td></tr></table>
"""


class TaipeiTests(unittest.TestCase):
    def run_list(self, html):
        def fetch(url):
            self.assertEqual(url, INDEX)
            return html

        with patch.object(taipei, "reviewed", return_value=IMAGES):
            return taipei.collect(fetch, date(2026, 12, 21))

    def test_known_images_are_checked_without_fresh_automatic_events(self):
        self.assertEqual(self.run_list(SAMPLE), ([], True))

    def test_image_or_offer_changes_require_review(self):
        for html in [
            "", "<html>拒絕連線</html>", SAMPLE.replace('id="gift"', ""),
            SAMPLE.replace(SECOND, "images/2026_12_new17.jpg"),
            SAMPLE.replace(SECOND, "https://other.example/foreign.jpg"),
            SAMPLE.replace(f'<img src="{FIRST}">', ""),
            SAMPLE.replace("海報電影", "別部電影"),
            SAMPLE.replace("獨家特典", "獨家特典已送完"),
            SAMPLE.replace("</table>", '<tr><td><img src="images/new.jpg"></td></tr></table>'),
        ]:
            with self.subTest(html=html), self.assertRaises(ValueError):
                self.run_list(html)

    def test_reviewed_list_includes_images_without_posters(self):
        self.assertIn(("正義女聲", INDEX.removesuffix("news.html") + "images/2026_12_new19.jpg"),
                      taipei.reviewed())
