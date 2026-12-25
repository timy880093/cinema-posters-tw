"""在自己的電腦讀取雲端排程無法讀取的影城，不使用 AI，結果寫成 JSON"""

import argparse
import json
from pathlib import Path

from .browser import Browser
from .pipeline import collect
from .registry import SOURCES

# 這兩家的官網只接受一般瀏覽器，其餘直接連線
BROWSER = ("vieshow", "venice")


def read(key: str) -> dict:
    source = SOURCES[key]
    if key in BROWSER:
        with Browser(source) as fetch:
            status, checked, events = collect(source, fetch)
    else:
        status, checked, events = collect(source)
    return {"status": status, "checkedAt": checked, "events": events}


def main(argv=None) -> int:
    local = [key for key, source in SOURCES.items() if source.stopped]
    parser = argparse.ArgumentParser(description="讀取雲端排程無法讀取的影城")
    parser.add_argument("sources", nargs="*", metavar="影城代碼", help="、".join(local) + "，省略時全部讀取")
    parser.add_argument("--output", type=Path, required=True, help="寫入結果的 JSON")
    args = parser.parse_args(argv)
    if unknown := set(args.sources) - set(local):
        parser.error("不支援的影城代碼 " + "、".join(sorted(unknown)))
    results = {}
    for key in args.sources or local:
        results[key] = read(key)
        print(f"{key} {results[key]['status']} {len(results[key]['events'])} 筆")
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if all(row["status"] == "ok" for row in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
