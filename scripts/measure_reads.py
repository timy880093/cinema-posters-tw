"""用本機發布檔測量同源傳輸量與並發讀取，固定只連回環位址"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import ceil
from pathlib import Path
import platform
from threading import Barrier, Thread
from time import perf_counter


FILES = ("index.html", "app.js", "styles.css", "ticket.svg", "data.json")
CLIENTS = 50
ROUNDS = 4
BUDGET = 100 * 1024


def load(directory):
    assets = {}
    for name in FILES:
        path = directory / name
        if path.is_symlink() or not path.is_file() or not (body := path.read_bytes()):
            raise ValueError(f"需要非空的一般檔案 {path}")
        assets[name] = gzip.compress(body, compresslevel=6, mtime=0)
    return assets


def matches(response, expected):
    data = response.read()
    return response.status == 200 and response.getheader("Content-Encoding") == "gzip" and data == expected


def benchmark(assets):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_GET(self):
            body = assets.get(self.path.removeprefix("/"))
            if not body:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        request_queue_size = CLIENTS * 2

    ready = Barrier(CLIENTS + 1, timeout=15)

    def reader(_):
        connection = HTTPConnection(*server.server_address, timeout=5)
        samples = []
        ready.wait()
        try:
            for name in FILES * ROUNDS:
                start = perf_counter()
                try:
                    connection.request("GET", f"/{name}", headers={"Accept-Encoding": "gzip"})
                    if matches(connection.getresponse(), assets[name]):
                        samples.append(perf_counter() - start)
                except (OSError, HTTPException):
                    connection.close()
        finally:
            connection.close()
        return samples

    with Server(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            with ThreadPoolExecutor(max_workers=CLIENTS) as pool:
                results = pool.map(reader, range(CLIENTS))
                started = perf_counter()
                ready.wait()
                samples = [value for batch in results for value in batch]
                elapsed = perf_counter() - started
        finally:
            server.shutdown()
            thread.join()
    return samples, elapsed


def main(directory):
    assets = load(directory)
    print(platform.system(), platform.release(), platform.machine(), "Python", platform.python_version())
    raw = 0
    for name, body in assets.items():
        length = len(gzip.decompress(body))
        raw += length
        print(f"{name} 原始 {length} B，gzip {len(body)} B")
    size = sum(map(len, assets.values()))
    print(f"合計原始 {raw} B，gzip {size} B，預算 {BUDGET} B，每月 100 GB 估計冷啟動 {100_000_000_000 // size} 次")
    samples, elapsed = benchmark(assets)
    total = CLIENTS * ROUNDS * len(FILES)
    errors = total - len(samples)
    p95 = f"{sorted(samples)[ceil(len(samples) * 0.95) - 1] * 1000:.2f} ms" if samples else "無成功樣本"
    print(f"本機 {CLIENTS} 並發，讀取 {total} 次，錯誤 {errors}，成功 {len(samples) / elapsed:.1f} 次/秒，p95 {p95}")
    return int(errors > 0 or size > BUDGET)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="靜態發布目錄")
    try:
        raise SystemExit(main(parser.parse_args().directory))
    except (ValueError, OSError) as error:
        parser.error(str(error))
