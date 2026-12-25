"""本機讀取只收擴充功能交回的指定頁面，不連即時官網，也不需要 Dia"""

import http.client
import json
import unittest
from unittest.mock import patch

from posters.browser import Browser
from posters.fetch import FetchError
from posters.registry import SOURCES

HOST = "https://www.venice-cinemas.com.tw"
LIST = HOST + "/news.php?PID=2"
TAB = "5DD444A8-C410-4319"


class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.replies = {HOST + "/robots.txt": [(200, "<pre>User-agent: *\nDisallow: /private</pre>")]}
        self.opened = []
        self.closed = []
        self.browser = Browser(SOURCES["venice"], port=0, control=self.control)
        self.browser.delay = 0
        self.addCleanup(self.browser.__exit__)

    def control(self, script, *values):
        if script.startswith("close"):
            self.closed.append(values)
            return ""
        url = values[-1]
        self.opened.append(url)
        for status, html in self.replies.get(url, []):
            self.send(url, status, html)
        return TAB

    def send(self, url, status, html="", *, origin="chrome-extension://abc", host=None):
        port = self.browser.server.server_port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("POST", "/", json.dumps({"url": url, "status": status, "html": html}),
                     {"Origin": origin, "Host": host or f"127.0.0.1:{port}"})
        return conn.getresponse().status

    def test_reads_requested_page_in_one_tab(self):
        self.replies[LIST] = [(200, "<h1>最新活動</h1>")]
        self.assertEqual(self.browser(LIST), "<h1>最新活動</h1>")
        self.assertEqual(self.opened, [HOST + "/robots.txt", LIST])
        self.browser.__exit__()
        self.assertEqual(self.closed, [(TAB,)])

    def test_waits_for_site_check_without_acting(self):
        self.replies[LIST] = [(403, "Just a moment..."), (200, "活動")]
        self.assertEqual(self.browser(LIST), "活動")

    def test_refused_missing_and_unrelated_pages_fail(self):
        for replies, message in (([(403, "")], "HTTP 403"), ([], "擴充功能"), ([(404, "")], "HTTP 404")):
            with self.subTest(replies=replies), patch("posters.browser.PAGE_SECONDS", 0.2):
                self.replies[LIST] = replies
                with self.assertRaisesRegex(FetchError, message):
                    self.browser(LIST)
        with patch("posters.browser.PAGE_SECONDS", 0.2), self.assertRaises(FetchError):
            self.replies[LIST] = []
            self.send(HOST + "/news-view.php?sn=1", 200, "使用者自己開的頁面")
            self.browser(LIST)

    def test_rejects_other_hosts_and_disallowed_paths(self):
        for url in ("https://example.com/", "http://www.venice-cinemas.com.tw/", HOST + "/private/x"):
            with self.subTest(url=url), self.assertRaises(FetchError):
                self.browser(url)
        self.assertEqual(self.opened, [HOST + "/robots.txt"])

    def test_receiver_accepts_extension_only(self):
        self.assertEqual(self.send(LIST, 200, origin="https://example.com"), 403)
        self.assertEqual(self.send(LIST, 200, origin=""), 403)
        self.assertEqual(self.send(LIST, 200, host="example.com"), 403)
        self.assertEqual(self.send(LIST, "abc"), 400)
        self.assertTrue(self.browser.server.pages.empty())


if __name__ == "__main__":
    unittest.main()
