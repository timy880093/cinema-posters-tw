"""從實際來源入口驗證公開工作紀錄，所有網路回應都在本機模擬"""

from contextlib import nullcontext, redirect_stderr
from io import StringIO
import socket
import unittest
from unittest.mock import MagicMock, patch

from posters.pipeline import collect
from posters.registry import SOURCES


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(patch("posters.fetch.time.sleep"))

    def test_403_locates_rules_or_listing_without_leaking_response(self):
        denied = (403, "https://example.org/private", "private\n::warning::hidden")
        for responses, target in [([denied], "robots.txt"), ([(404, None, ""), denied], "公告入口")]:
            with self.subTest(target=target), patch("posters.fetch.request", side_effect=responses) as send:
                with redirect_stderr(StringIO()) as output:
                    self.assertEqual(collect(SOURCES["miranew"]), ("error", None, []))
                self.assertEqual(send.call_count, len(responses))
                self.assertIn("HTTP 403", output.getvalue())
                self.assertIn(f"位置={target}", output.getvalue())
                self.assertNotIn("private", output.getvalue())
                self.assertNotIn("::warning::", output.getvalue())

    @patch("posters.fetch.socket.getaddrinfo", return_value=[
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
    ])
    @patch("posters.fetch.socket.socket")
    def test_tcp_timeout_records_attempts_before_http(self, open_socket, lookup):
        connect = open_socket.return_value.connect
        connect.side_effect = TimeoutError("private")
        self.assertEqual(collect(SOURCES["sk"]), ("error", None, []))
        self.assertEqual(connect.call_count, 2)
        log = self.log.getvalue()
        self.assertIn("連線逾時", log)
        self.assertEqual(log.count("階段=TCP連線"), 2)
        self.assertIn("位置=robots.txt", log)
        self.assertNotIn("private", log)
        self.assertNotIn("8.8.8.8", log)

    @patch("posters.fetch.HTTPS.getresponse")
    @patch("posters.fetch.HTTPS.request")
    def test_denial_evidence_is_fixed_and_read_failure_does_not_retry(self, send, getresponse):
        response = getresponse.return_value.__enter__.return_value
        response.status = 403
        for marker, sample, expected in [
            ("challenge", b"", "Cloudflare驗證頁"),
            ("challenge\n::warning::private", b"Access Denied /robots.txt private", "一般拒絕頁"),
            ("", b"Access Denied https://errors.edgesuite.net/private", "Akamai拒絕頁"),
            ("", b"Automated requests are not allowed", "拒絕自動請求"),
            ("", b"configured to block access from your country", "地區限制"),
            ("", b"does not block access from your country", "未辨識"),
            ("", b"/robots.txt cloudflare bot private", "未辨識"),
            ("", TimeoutError("private"), "讀取失敗"),
        ]:
            with self.subTest(expected=expected), redirect_stderr(StringIO()) as output:
                send.reset_mock()
                response.read1.reset_mock()
                response.read1.side_effect = [sample]
                headers = {"cf-mitigated": marker, "content-type": "text/html", "location": "private"}
                response.getheader.side_effect = lambda k, default=None: headers.get(k.lower(), default)
                self.assertEqual(collect(SOURCES["vieshow"]), ("error", None, []))
                send.assert_called_once()
                if marker == "challenge":
                    response.read1.assert_not_called()
                else:
                    response.read1.assert_called_once_with(8192)
                log = output.getvalue()
                self.assertIn("HTTP 403", log)
                self.assertIn("訊號=" + expected, log)
                self.assertNotIn("private", log)
                self.assertNotIn("::warning::", log)

    def test_redirect_does_not_record_external_path_or_query(self):
        responses = [(302, "/private?secret=1", ""), (403, None, "")]
        with patch("posters.fetch.request", side_effect=responses):
            self.assertEqual(collect(SOURCES["venice"]), ("error", None, []))
        log = self.log.getvalue()
        self.assertIn("位置=robots.txt 轉址=1", log)
        self.assertNotIn("private", log)
        self.assertNotIn("secret", log)

    @patch("posters.fetch.HTTPS.getresponse", side_effect=[TimeoutError("private"), TimeoutError()])
    @patch("posters.fetch.HTTPS.request")
    def test_headers_timeout_distinct_from_connect(self, send, getresponse):
        self.assertEqual(collect(SOURCES["mld"]), ("error", None, []))
        log = self.log.getvalue()
        self.assertEqual(log.count("階段=等待回應標頭"), 2)
        self.assertIn("嘗試=1", log)
        self.assertIn("嘗試=2", log)
        self.assertRegex(log, r"耗時=\d+ms")
        self.assertNotIn("private", log)

    @patch("posters.fetch.socket.getaddrinfo", side_effect=socket.gaierror("private"))
    def test_dns_failure_does_not_expose_resolver_details(self, lookup):
        self.assertEqual(collect(SOURCES["sk"]), ("error", None, []))
        lookup.assert_called_once()
        self.assertIn("階段=DNS解析", self.log.getvalue())
        self.assertNotIn("private", self.log.getvalue())

    @patch("posters.fetch.tls_context")
    @patch("posters.fetch.socket.getaddrinfo", return_value=[
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
    ])
    @patch("posters.fetch.socket.socket")
    def test_timeout_in_handshake(self, open_socket, lookup, tls):
        tls.return_value.wrap_socket.side_effect = TimeoutError("private")
        self.assertEqual(collect(SOURCES["sk"]), ("error", None, []))
        self.assertEqual(self.log.getvalue().count("階段=TLS交握"), 2)
        self.assertNotIn("private", self.log.getvalue())

    @patch("posters.fetch.HTTPS.getresponse")
    @patch("posters.fetch.HTTPS.request")
    def test_body_timeout_then_denial_keeps_each_attempt_separate(self, send, getresponse):
        slow = MagicMock(status=200, headers={"Content-Type": "text/html"})
        slow.read1.side_effect = TimeoutError("private")
        denied = MagicMock(status=403)
        denied.getheader.return_value = "challenge"
        getresponse.side_effect = [nullcontext(slow), nullcontext(denied)]
        self.assertEqual(collect(SOURCES["mld"]), ("error", None, []))
        self.assertEqual(send.call_count, 2)
        log = self.log.getvalue()
        self.assertIn("嘗試=1 階段=讀取本文", log)
        self.assertIn("嘗試=2 階段=HTTP回應", log)
        self.assertEqual(log.count("訊號=Cloudflare驗證頁"), 1)
        self.assertNotIn("private", log)

    @patch("posters.fetch.HTTPS.getresponse")
    @patch("posters.fetch.HTTPS.request")
    def test_unsupported_response_is_not_sampled(self, send, getresponse):
        response = getresponse.return_value.__enter__.return_value
        response.status = 403
        for content, encoding in [("text/html", "gzip"), ("image/png", "identity")]:
            with self.subTest(content=content), redirect_stderr(StringIO()) as output:
                headers = {"content-type": content, "content-encoding": encoding}
                response.getheader.side_effect = lambda k, default=None: headers.get(k.lower(), default)
                self.assertEqual(collect(SOURCES["venice"]), ("error", None, []))
                self.assertIn("訊號=未辨識", output.getvalue())
                response.read1.assert_not_called()
