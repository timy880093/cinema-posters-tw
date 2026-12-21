"""每次更新各自持有一份有預算、只讀公開頁面的擷取器"""

from functools import cache
import http.client
import ipaddress
import socket
import ssl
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


class HTTPS(http.client.HTTPConnection):
    default_port = 443

    def connect(self):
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
        raw = socket.socket(family, kind, protocol)
        try:
            raw.settimeout(self.timeout)
            raw.connect(addr)
            self.sock = tls_context().wrap_socket(raw, server_hostname=self.host)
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


def request(url: str, timeout: float) -> tuple[int, str | None, str]:
    deadline = time.monotonic() + timeout
    parts = urlsplit(url)
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    if parts.query:
        path += "?" + quote(parts.query, safe="/%:@!$&'()*+,;=-._~?")
    connection = HTTPS(parts.netloc, timeout=timeout)
    try:
        connection.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
        with connection.getresponse() as response:
            return response.status, response.getheader("Location"), (
                read_page(response, deadline=deadline) if response.status == 200 else ""
            )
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

    def _send(self, url: str) -> tuple[int, str | None, str]:
        now = time.monotonic()
        wait = max(0.0, self.last + self.delay - now)
        available = self.deadline - now - wait
        if self.stopped or self.count >= MAX_REQUESTS or available <= 0:
            raise FetchError("來源已停止或超過擷取限制")
        if wait:
            time.sleep(wait)
        self.count += 1
        self.last = time.monotonic()
        try:
            reply = request(url, min(available, 10))
        except TimeoutError as error:
            # 每家影城每輪只容許一次暫時逾時重試，仍計入原請求、速率及總時間限制
            if self.retried_timeout:
                raise FetchError("連線逾時") from error
            self.retried_timeout = True
            return self._send(url)
        except ssl.SSLError as error:
            raise FetchError("TLS 驗證或連線失敗") from error
        except socket.gaierror as error:
            raise FetchError("DNS 解析失敗") from error
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise FetchError("連線或回應格式錯誤") from error
        if time.monotonic() > self.deadline:
            raise FetchError("來源已逾時")
        return reply

    def _read(self, url: str, *, robots: bool = False) -> str:
        for _ in range(4):
            if not robots or url != self.source.robots_redirect:
                self._check(url)
            url = urldefrag(url).url
            if self.robots and not self.robots.can_fetch(USER_AGENT, url):
                raise FetchError("官網未開放此路徑")
            status, location, body = self._send(url)
            if status == 200:
                return body
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            if robots and status in (404, 410):
                return ""
            if status in (401, 403, 429, 503):
                self.stopped = True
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
