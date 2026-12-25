"""借用使用者的 Dia 讀取公開活動頁，網頁由 extension/ 交回，不執行頁面指令也不處理驗證"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from queue import Empty, Queue
import re
import subprocess
from threading import Thread
import time
from urllib.parse import urldefrag
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from .fetch import MAX_REQUESTS, MAX_RESPONSE, USER_AGENT, FetchError
from .registry import Source
from .validation import check_url

PORT = 47831
MAX_SECONDS = 600
PAGE_SECONDS = 30


def dia(script: str, *values: str) -> str:
    """網址以參數傳入，不拼進指令"""
    code = f'on run argv\ntell application "Dia"\n{script}\nend tell\nend run'
    try:
        done = subprocess.run(["osascript", "-e", code, *values], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise FetchError("無法控制 Dia") from error
    if done.returncode:
        raise FetchError("無法控制 Dia")
    return done.stdout.strip()


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        # 一般網頁也能連到本機，只收擴充功能送來的內容
        if (not self.headers.get("Origin", "").startswith("chrome-extension://")
                or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
                or not length.isdecimal() or int(length) > MAX_RESPONSE):
            self.send_error(403)
            return
        try:
            page = json.loads(self.rfile.read(int(length)))
            self.server.pages.put((str(page["url"]), int(page["status"]), str(page["html"])))
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


class Browser:
    def __init__(self, source: Source, *, port: int = PORT, control=dia):
        self.source = source
        self.control = control
        self.delay = 3.0
        self.last = 0.0
        self.count = 0
        self.robots: RobotFileParser | None = None
        self.server = ThreadingHTTPServer(("127.0.0.1", port), Receiver)
        self.server.pages = Queue()
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.tab = ""
        self.deadline = time.monotonic() + MAX_SECONDS

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.server.shutdown()
        self.server.server_close()
        if self.tab:
            self.control("close (first tab of front window whose id is (item 1 of argv))", self.tab)

    def _open(self, url: str) -> tuple[int, str]:
        time.sleep(max(0.0, self.last + self.delay - time.monotonic()))
        self.count += 1
        if self.count > MAX_REQUESTS or time.monotonic() > self.deadline:
            raise FetchError("超過擷取限制")
        self.last = time.monotonic()
        if self.tab:
            self.control("set URL of (first tab of front window whose id is (item 1 of argv)) to (item 2 of argv)",
                         self.tab, url)
        else:
            created = self.control(
                "tell front window to return id of (make new tab with properties {URL:(item 1 of argv)})", url)
            if not re.fullmatch(r"[0-9A-Fa-f-]{8,64}", created):
                raise FetchError("無法開啟 Dia 分頁")
            self.tab = created
        status = None
        end = min(self.last + PAGE_SECONDS, self.deadline)
        while (left := end - time.monotonic()) > 0:
            try:
                actual, status, html = self.server.pages.get(timeout=left)
            except Empty:
                break
            # 網站自行檢查瀏覽器時會先回 403 再重新載入，只等待，不代替使用者操作
            if urldefrag(actual).url == url and status in (200, 404, 410):
                return status, html
        raise FetchError(f"瀏覽器未讀到頁面，HTTP {status}" if status else "瀏覽器未讀到頁面，請確認擴充功能已啟用")

    def __call__(self, url: str) -> str:
        try:
            check_url(self.source, url)
        except ValueError as error:
            raise FetchError("連線網址不合法") from error
        if self.robots is None:
            status, html = self._open(f"https://{self.source.host}/robots.txt")
            rules = RobotFileParser()
            rules.parse(BeautifulSoup(html, "html.parser").get_text().splitlines() if status == 200 else [])
            self.delay = max(self.delay, rules.crawl_delay(USER_AGENT) or 0)
            self.robots = rules
        if not self.robots.can_fetch(USER_AGENT, url):
            raise FetchError("官網未開放此路徑")
        status, html = self._open(urldefrag(url).url)
        if status != 200:
            raise FetchError(f"官網回應 HTTP {status}")
        return html
