"""以明確的首次、更新或驗證模式處理資料，輸出檔只在驗證完成後替換"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .pipeline import refresh, utc_now
from .registry import SOURCES
from .validation import MAX_BYTES, DataError, event_source, require, validate_event, validate_snapshot

VERIFIED = Path(__file__).resolve().parent.parent / "verified"


def unique_object(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "JSON 欄位重複")
    return obj


def read_json(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "JSON 超出上限")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)


def read_snapshot(path: Path, *, allow_original: bool = False) -> dict:
    snapshot = read_json(path)
    validate_snapshot(snapshot, allow_original=allow_original)
    require(snapshot["generatedAt"] <= utc_now(), "快照時間晚於現在")
    return snapshot


def read_verified() -> tuple[list[dict], set[str]]:
    removed = read_json(VERIFIED / "withdrawn.json")
    require(isinstance(removed, list), "撤除清單格式錯誤")
    for key in removed:
        event_source(key)
    require(len(set(removed)) == len(removed), "撤除清單重複")

    manual = []
    now = utc_now()
    for file in sorted(VERIFIED.glob("*.json")):
        if file.name == "withdrawn.json":
            continue
        require(file.stem in SOURCES, "人工核對清單來源不明")
        rows = read_json(file)
        require(isinstance(rows, list), "人工核對清單格式錯誤")
        for row in rows:
            validate_event(row)
            require(row["origin"] == "verified" and row["source"] == file.stem,
                    "人工核對清單的來源有誤")
            require(row["checkedAt"] <= now, "人工核對時間晚於現在")
            manual.append(row)
    require(len({row["id"] for row in manual}) == len(manual), "人工核對清單重複")
    return manual, set(removed)


def write_snapshot(path: Path, snapshot: dict) -> None:
    payload = (json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    require(len(payload) <= MAX_BYTES, "快照大小超出上限")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
        temp.write(payload)
        temp.close()
        Path(temp.name).replace(path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="更新或檢查海報場資料")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--bootstrap", action="store_true", help="首次更新，沒有前版資料")
    mode.add_argument("--previous", type=Path, help="從前版 JSON 更新")
    mode.add_argument("--validate", type=Path, help="離線驗證既有 JSON")
    parser.add_argument("--output", type=Path, help="通過驗證後寫入的 JSON")
    args = parser.parse_args(argv)
    if bool(args.validate) == bool(args.output):
        parser.error("更新模式須指定 --output，驗證模式不可指定 --output")

    try:
        previous = None
        if args.validate:
            snapshot = read_snapshot(args.validate, allow_original=True)
        else:
            previous = read_snapshot(args.previous, allow_original=True) if args.previous else None
            manual, withdrawn = read_verified()
            snapshot = refresh(previous, manual, withdrawn)
            write_snapshot(args.output, snapshot)
        verified_counts = Counter(
            event["source"] for event in snapshot["events"] if event["origin"] == "verified"
        )
        old = {e["id"]: e for e in previous["events"]} if previous else {}
        reused = Counter(e["source"] for e in snapshot["events"]
                         if e["origin"] == "automatic" and old.get(e["id"]) == e)
        for row in snapshot["sources"]:
            key = row["id"]
            automatic = row["count"] - verified_counts[key]
            summary = (f"自動資料 {automatic} 筆" if args.validate else
                       f"本輪自動 {automatic - reused[key]} 筆，沿用自動 {reused[key]} 筆")
            print(f"{key} {row['status']} {summary}，人工 {verified_counts[key]} 筆")
        return 0
    except (ValueError, OSError, RecursionError) as error:
        reason = str(error) if isinstance(error, DataError) else type(error).__name__
        print(f"資料未發布（{reason}）", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
