"""每次更新各自持有一份有預算、只讀公開頁面的擷取器"""

from dataclasses import dataclass
from functools import cache
import http.client
import ipaddress
import socket
import ssl
import sys
import time
from urllib.parse import quote, urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from .registry import Source
from .validation import check_url

MAX_RESPONSE = 2 * 1024 * 1024
MAX_REQUESTS = 96
MAX_SECONDS = 180
USER_AGENT = "CinemaPostersTW/1.0 (+https://github.com/timy880093/cinema-posters-tw)"


@cache
def tls_context() -> ssl.SSLContext:
    # 僅連線時載入信任清單，驗證快照的工作只用標準函式庫
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


class FetchError(RuntimeError):
    """來源拒絕、無法讀取或超過擷取限制"""


@dataclass
class Attempt:
    """只存程式內定的階段和拒絕訊號，每次連線獨立記錄"""

    stage: str = "送出請求"
    signal: str = ""


class HTTPS(http.client.HTTPConnection):
    default_port = 443

    def __init__(self, host, *, timeout, attempt=None):
        super().__init__(host, timeout=timeout)
        self.attempt = attempt or Attempt()

    def connect(self):
        self.attempt.stage = "DNS解析"
        addresses = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
        if not addresses:
            raise FetchError("找不到主機")
        for _, _, _, _, addr in addresses:
            ip = ipaddress.ip_address(addr[0])
            if not ip.is_global or ip.is_multicast or ip.is_reserved:
                raise FetchError("非公開網路位址")
        # 直接連至這次驗過的數字位址，保留官網主機名稱給 TLS 驗證及 SNI
        family, kind, protocol, _, addr = next(
            (entry for entry in addresses if entry[0] == socket.AF_INET), addresses[0]
        )
        self.attempt.stage = "TCP連線"
        raw = socket.socket(family, kind, protocol)
        try:
            raw.settimeout(self.timeout)
            raw.connect(addr)
            self.attempt.stage = "TLS交握"
            self.sock = tls_context().wrap_socket(raw, server_hostname=self.host)
            self.attempt.stage = "送出請求"
        except Exception:
            raw.close()
            raise


def read_page(response: http.client.HTTPResponse, *, deadline: float = float("inf")) -> str:
    headers = response.headers
    if headers.get("Content-Type", "").partition(";")[0].strip().lower() not in {
        "text/html", "application/xhtml+xml", "text/plain", "application/json"
    } or headers.get("Content-Encoding", "identity").lower() != "identity":
        raise FetchError("不支援的回應類型或壓縮格式")
    length = headers.get("Content-Length")
    if length is not None and (not length.isdecimal() or int(length) > MAX_RESPONSE):
        raise FetchError("回應長度不合法或過大")
    body = bytearray()
    while chunk := response.read1(65536):
        if time.monotonic() > deadline:
            raise FetchError("回應時間超出上限")
        body.extend(chunk)
        if len(body) > MAX_RESPONSE:
            raise FetchError("回應超過上限")
    if length is not None and len(body) != int(length):
        raise FetchError("回應不完整")
    charset = headers.get_content_charset("utf-8").lower().replace("_", "-")
    if charset not in {"utf-8", "utf8", "big5", "cp950", "us-ascii"}:
        raise FetchError("不支援的文字編碼")
    return body.decode(charset).removeprefix("\ufeff")


def denial_signal(response: http.client.HTTPResponse) -> str:
    """只分類當次 403 的固定訊號，不保存或輸出官網原文"""
    if response.getheader("cf-mitigated") == "challenge":
        return "Cloudflare驗證頁"
    content = response.getheader("Content-Type", "").partition(";")[0].strip().lower()
    encoding = response.getheader("Content-Encoding", "identity").lower()
    if content not in {"text/html", "text/plain"} or encoding != "identity":
        return "未辨識"
    try:
        sample = response.read1(8192).lower()
    except (OSError, ValueError, http.client.HTTPException):
        # 已收到 403，即使讀取說明逾時也必須停讀
        return "讀取失敗"
    if b"automated requests are not allowed" in sample:
        return "拒絕自動請求"
    if b"configured to block access from your country" in sample:
        return "地區限制"
    if b"access denied" in sample:
        if b"https://errors.edgesuite.net/" in sample or response.getheader("Server") == "AkamaiGHost":
            return "Akamai拒絕頁"
        return "一般拒絕頁"
    return "未辨識"


def request(url: str, timeout: float, attempt: Attempt) -> tuple[int, str | None, str]:
    deadline = time.monotonic() + timeout
    parts = urlsplit(url)
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    if parts.query:
        path += "?" + quote(parts.query, safe="/%:@!$&'()*+,;=-._~?")
    connection = HTTPS(parts.netloc, timeout=timeout, attempt=attempt)
    try:
        connection.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
        attempt.stage = "等待回應標頭"
        with connection.getresponse() as response:
            attempt.stage = "HTTP回應"
            if response.status == 403:
                attempt.signal = denial_signal(response)
            body = ""
            if response.status == 200:
                attempt.stage = "讀取本文"
                body = read_page(response, deadline=deadline)
            return response.status, response.getheader("Location"), body
    finally:
        connection.close()


class Fetcher:
    def __init__(self, source: Source):
        self.source = source
        self.deadline = time.monotonic() + MAX_SECONDS
        self.count = 0
        self.last = 0.0
        self.delay = 0.5
        self.stopped = False
        self.retried_timeout = False
        self.robots: RobotFileParser | None = None

    def _check(self, url: str) -> None:
        try:
            check_url(self.source, url)
        except ValueError as error:
            raise FetchError("連線網址不合法") from error

    def _send(self, url: str, target: str, redirects: int, *, retry: bool = False) -> tuple[int, str | None, str]:
        now = time.monotonic()
        wait = max(0.0, self.last + self.delay - now)
        available = self.deadline - now - wait
        if self.stopped or self.count >= MAX_REQUESTS or available <= 0:
            raise FetchError("來源已停止或超過擷取限制")
        if wait:
            time.sleep(wait)
        self.count += 1
        self.last = time.monotonic()
        attempt = Attempt()

        def report(result: str) -> None:
            elapsed = int(1000 * (time.monotonic() - self.last))
            signal = f" 訊號={attempt.signal}" if attempt.signal else ""
            print(f"{self.source.id} 擷取診斷 位置={target} 轉址={redirects} 請求={self.count} "
                  f"嘗試={2 if retry else 1} 階段={attempt.stage} 耗時={elapsed}ms 結果={result}{signal}",
                  file=sys.stderr)

        try:
            reply = request(url, min(available, 10), attempt)
        except TimeoutError as error:
            report("連線逾時")
            # 每家影城每輪只容許一次暫時逾時重試，仍計入原請求、速率及總時間限制
            if self.retried_timeout:
                raise FetchError("連線逾時") from error
            self.retried_timeout = True
            return self._send(url, target, redirects, retry=True)
        except ssl.SSLError as error:
            report("TLS錯誤")
            raise FetchError("TLS 驗證或連線失敗") from error
        except socket.gaierror as error:
            report("DNS錯誤")
            raise FetchError("DNS 解析失敗") from error
        except (OSError, ValueError, http.client.HTTPException) as error:
            report("連線或回應格式錯誤")
            raise FetchError("連線或回應格式錯誤") from error
        except FetchError:
            report("連線或回應檢查失敗")
            raise
        status = reply[0]
        if status in (401, 403, 429, 503):
            self.stopped = True
        if status >= 400 and not (target == "robots.txt" and status in (404, 410)):
            report(f"HTTP {status}")
        if time.monotonic() > self.deadline:
            raise FetchError("來源已逾時")
        return reply

    def _read(self, url: str, *, robots: bool = False) -> str:
        # 只記錄入口類別，轉址、分頁和明細可能含有外站提供的敏感字串
        target = "robots.txt" if robots else ("公告入口" if url == self.source.url else "其他頁")
        for redirects in range(4):
            if not robots or url != self.source.robots_redirect:
                self._check(url)
            url = urldefrag(url).url
            if self.robots and not self.robots.can_fetch(USER_AGENT, url):
                raise FetchError("官網未開放此路徑")
            status, location, body = self._send(url, target, redirects)
            if status == 200:
                return body
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            if robots and status in (404, 410):
                return ""
            raise FetchError(f"官網回應 HTTP {status}")
        raise FetchError("轉址次數過多")

    def __call__(self, url: str) -> str:
        self._check(url)
        if self.robots is None:
            rules = RobotFileParser()
            try:
                content = self._read(f"https://{self.source.host}/robots.txt", robots=True)
                rules.parse(content.splitlines())
                rate = rules.request_rate(USER_AGENT)
                if rate and not rate.requests:
                    raise FetchError("官網要求暫停讀取")
                self.delay = max(self.delay, rules.crawl_delay(USER_AGENT) or 0,
                                 rate.seconds / rate.requests if rate else 0)
                self.robots = rules
            except Exception:
                self.stopped = True
                raise
        return self._read(url)
