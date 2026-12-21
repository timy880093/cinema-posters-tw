from email.message import Message
import socket
import ssl
import unittest
from unittest.mock import MagicMock, patch

from posters.fetch import FetchError, Fetcher, HTTPS, MAX_RESPONSE, read_page
from posters.registry import SOURCES


SITE = SOURCES["showtimes"]
ROBOT_URL = f"https://{SITE.host}/robots.txt"
OK_ROBOTS = (200, None, "User-agent: *\nAllow: /\nDisallow: /member/")
OK_PAGE = (200, None, "<html>電影活動</html>")


def addresses(*ips):
    return [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
        for ip in ips
    ]


class ConnectionTests(unittest.TestCase):
    @patch("posters.fetch.socket.getaddrinfo")
    @patch("posters.fetch.socket.socket")
    def test_dns_all_addresses_checked_before_connection(self, open_socket, lookup):
        for ip in ("127.0.0.1", "172.31.1.1", "169.254.169.254", "0.0.0.0",
                   "100.64.0.1", "::1", "::ffff:192.168.1.1", "224.0.0.1"):
            with self.subTest(ip=ip), self.assertRaises(FetchError):
                lookup.return_value = addresses("8.8.8.8", ip)
                HTTPS(SITE.host, timeout=1).connect()
        open_socket.assert_not_called()

    @patch("posters.fetch.tls_context")
    @patch("posters.fetch.socket.getaddrinfo")
    @patch("posters.fetch.socket.socket")
    def test_single_dns_lookup_pinned_ip_and_tls_hostname(self, open_socket, lookup, tls):
        lookup.return_value = addresses("8.8.8.8")
        connection = HTTPS(SITE.host, timeout=1)
        connection.connect()
        raw = open_socket.return_value
        raw.connect.assert_called_once_with(("8.8.8.8", 443))
        lookup.assert_called_once()
        tls.return_value.wrap_socket.assert_called_once_with(raw, server_hostname=SITE.host)

    def test_missing_content_type_and_slow_body(self):
        response = MagicMock()
        response.headers = Message()
        response.read1.side_effect = [b"ok", b""]
        with self.assertRaises(FetchError):
            read_page(response)
        response.headers["Content-Type"] = "text/html"
        response.read1.side_effect = [b"h", b"i", b""]
        with self.assertRaises(FetchError), patch("posters.fetch.time.monotonic", return_value=3):
            read_page(response, deadline=2)

    def test_http_body_checks(self):
        response = MagicMock()
        response.headers = Message()
        response.headers["Content-Type"] = "text/html; charset=UTF-8"
        response.read1.side_effect = ["影城".encode(), b""]
        self.assertEqual(read_page(response), "影城")
        for header, value in (
            ("Content-Type", "application/octet-stream"),
            ("Content-Length", "3"),
            ("Content-Length", str(MAX_RESPONSE + 1)),
            ("Content-Encoding", "gzip"),
        ):
            response.headers = Message()
            response.headers["Content-Type"] = "text/html"
            del response.headers[header]
            response.headers[header] = value
            response.read1.side_effect = [b"hi", b""]
            with self.subTest(header=header, value=value), self.assertRaises(FetchError):
                read_page(response)
        response.headers = Message()
        response.headers["Content-Type"] = "application/json"
        response.read1.side_effect = [b"A" * MAX_RESPONSE, b"B", b""]
        with self.assertRaises(FetchError):
            read_page(response)


class FetcherTests(unittest.TestCase):
    def setUp(self):
        self.fetch = Fetcher(SITE)
        self.request = self.enterContext(patch("posters.fetch.request"))
        self.sleep = self.enterContext(patch("posters.fetch.time.sleep"))

    def test_only_one_extra_request_per_source_after_a_timeout(self):
        self.request.side_effect = [OK_ROBOTS, TimeoutError("不可記錄"), OK_PAGE,
                                    TimeoutError("不可記錄"), OK_PAGE]
        self.assertEqual(self.fetch(SITE.url), OK_PAGE[2])
        with self.assertRaisesRegex(FetchError, "連線逾時") as error:
            self.fetch(SITE.url)
        self.assertNotIn("不可記錄", str(error.exception))
        self.assertEqual(self.request.call_count, 4)
        self.assertEqual(self.fetch.count, 4)
        self.assertEqual(self.sleep.call_count, 3)

    def test_robot_timeout_is_budgeted_and_rejection_never_retried(self):
        self.request.side_effect = [TimeoutError(), (403, None, ""), OK_PAGE]
        with self.assertRaisesRegex(FetchError, "403"):
            self.fetch(SITE.url)
        self.assertEqual(self.request.call_count, 2)
        self.assertEqual(self.request.call_args.args[0], ROBOT_URL)
        self.assertTrue(self.fetch.stopped)
        self.request.reset_mock()
        self.request.side_effect = [TimeoutError(), OK_ROBOTS]
        with patch("posters.fetch.MAX_REQUESTS", 1), self.assertRaises(FetchError):
            Fetcher(SITE)(SITE.url)
        self.assertEqual(self.request.call_count, 1)

    def test_tls_and_dns_errors_do_not_retry_or_leak_details(self):
        for exc, message in [(ssl.SSLError("秘密"), "TLS"), (socket.gaierror("秘密"), "DNS")]:
            with self.subTest(exc=exc):
                self.request.reset_mock()
                self.request.side_effect = exc
                with self.assertRaisesRegex(FetchError, message) as err:
                    Fetcher(SITE)(SITE.url)
                self.assertEqual(self.request.call_count, 1)
                self.assertNotIn("秘密", str(err.exception))

    def test_invalid_url_refused_before_any_request(self):
        with self.assertRaises(FetchError):
            self.fetch("https://www.ambassador.com.tw/home/EventList")
        self.request.assert_not_called()

    def test_honour_robots_and_fetch_once(self):
        self.request.side_effect = [OK_ROBOTS, OK_PAGE]
        self.assertEqual(self.fetch(SITE.url), OK_PAGE[2])
        with self.assertRaises(FetchError):
            self.fetch(f"https://{SITE.host}/member/private/")
        self.assertEqual([call.args[0] for call in self.request.call_args_list], [ROBOT_URL, SITE.url])
        self.sleep.assert_called_once()

    def test_crawl_delay_and_rate(self):
        self.request.side_effect = [
            (200, None, "User-agent: *\nCrawl-delay: 3\nRequest-rate: 1/5\n"), OK_PAGE,
        ]
        self.fetch(SITE.url)
        self.assertGreater(self.sleep.call_args.args[0], 4.8)

    def test_robots_redirects_and_not_found(self):
        self.request.side_effect = [
            (302, "/static/rules", ""), (404, None, ""), OK_PAGE,
        ]
        self.assertEqual(self.fetch(SITE.url), OK_PAGE[2])
        self.assertEqual(self.request.call_count, 3)

    def test_in89_robots_redirect_only_allows_the_official_alias(self):
        alias = "https://www.in89.com.tw/index.aspx"
        in89 = SOURCES["in89"]
        self.request.side_effect = [
            (302, alias, ""), (301, "https://www.in89cinemax.com/index.aspx", ""),
            OK_ROBOTS, OK_PAGE,
        ]
        fetch = Fetcher(in89)
        self.assertEqual(fetch(in89.url), OK_PAGE[2])
        with self.assertRaises(FetchError):
            fetch(alias)
        self.request.side_effect = [(302, alias + "?redirect=1", "")]
        with self.assertRaises(FetchError):
            Fetcher(in89)(in89.url)

    def test_rejected_or_rate_limited_source_stops(self):
        for status in (401, 403, 429, 503):
            with self.subTest(status=status):
                fetch = Fetcher(SITE)
                self.request.reset_mock()
                self.request.side_effect = [OK_ROBOTS, (status, None, "")]
                for _ in range(2):
                    with self.assertRaises(FetchError):
                        fetch(SITE.url)
                self.assertEqual(self.request.call_count, 2)

    def test_robots_not_reached(self):
        for status in (403, 429, 500):
            with self.subTest(status=status), self.assertRaises(FetchError):
                self.request.side_effect = [(status, None, "")]
                Fetcher(SITE)(SITE.url)

    def test_revalidate_every_redirect(self):
        for url in ("//127.0.0.1", "https://www.ambassador.com.tw/", "/member/profile"):
            self.request.side_effect = [OK_ROBOTS, (302, url, "")]
            with self.subTest(url=url), self.assertRaises(FetchError):
                Fetcher(SITE)(SITE.url)

    def test_redirect_loop_and_count_limit(self):
        self.request.side_effect = [OK_ROBOTS] + [(301, "/loop", "")] * 4
        with self.assertRaises(FetchError):
            self.fetch(SITE.url)
        self.assertLessEqual(self.request.call_count, 5)
        with patch("posters.fetch.MAX_REQUESTS", 1):
            self.request.side_effect = [OK_ROBOTS]
            with self.assertRaises(FetchError):
                Fetcher(SITE)(SITE.url)

    def test_deadline_and_timeout(self):
        with patch("posters.fetch.time.monotonic", return_value=float("inf")):
            with self.assertRaises(FetchError):
                self.fetch(SITE.url)
            self.request.assert_not_called()
        self.request.side_effect = TimeoutError
        with self.assertRaises(FetchError):
            self.fetch(SITE.url)
