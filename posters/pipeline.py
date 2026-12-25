"""分影城擷取與合併，失去網路時不把舊紀錄冒充新活動"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from importlib import import_module
import sys
from zoneinfo import ZoneInfo

from .fetch import Fetcher, FetchError
from .registry import SOURCES, Source
from .validation import (
    MAX_PER_SOURCE, DataError, calendar_day, check_url, require, timestamp, validate_event, validate_snapshot,
)

TAIPEI = ZoneInfo("Asia/Taipei")


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_collector(source: Source):
    return import_module(f"posters.sources.{source.id}{'_channel' if source.channel else ''}").collect


def collect(source: Source, fetch=None) -> tuple[str, str | None, list[dict]]:
    try:
        today = timestamp(utc_now()).astimezone(TAIPEI).date()
        fetch = fetch or Fetcher(replace(source, url=source.channel or source.url))
        rows, complete = load_collector(source)(fetch, today)
        checked = utc_now()
        require(isinstance(rows, list) and len(rows) <= MAX_PER_SOURCE, "來源資料格式或數量有誤")
        require(type(complete) is bool and (complete or len(rows) > 0), "來源未完整取得")
        events = []
        for row in rows:
            require(isinstance(row, dict) and not {"origin", "source", "checkedAt"}.intersection(row),
                    "來源不應改寫核對欄位")
            event = dict(row, source=source.id, origin="automatic", checkedAt=checked)
            if event.get("image") is not None:
                try:
                    check_url(source, event["image"], image=True)
                except ValueError:
                    # 官網偶爾會誤植內部網址，不保留圖址，仍讓影迷讀到已核實的公告
                    event.update(image=None, imageKind=None)
            validate_event(event)
            events.append(event)
        require(len({e["id"] for e in events}) == len(events), "來源內事件重複")
        return ("ok", checked, events) if complete else ("partial", None, events)
    except Exception as error:
        # 影城間互相隔離，外部頁面或第三方例外內容不能寫入公開工作記錄
        reason = str(error) if isinstance(error, (FetchError, DataError)) else type(error).__name__
        print(f"{source.id} 擷取失敗（{reason}）", file=sys.stderr)
        return "error", None, []


def retained(event: dict, cutoff: date) -> bool:
    if event["end"]:
        return calendar_day(event["end"]) >= cutoff
    checked = timestamp(event["checkedAt"]).astimezone(TAIPEI).date()
    start = calendar_day(event["start"]) if event["start"] else checked
    return max(start, checked) >= cutoff


def refresh(previous: dict | None, manual: list[dict], withdrawn: set[str]) -> dict:
    before = previous["events"] if previous else []
    last = {s["id"]: s["lastSuccessAt"] for s in previous["sources"]} if previous else {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        active = {key: source for key, source in SOURCES.items() if not source.stopped}
        results = dict.fromkeys(SOURCES, ("stopped", None, []))
        results.update(zip(active, pool.map(collect, active.values()), strict=True))
    generated = utc_now()
    if all(status in ("error", "stopped") for status, _, _ in results.values()):
        # 全敗時只准從有效前版刪除明列項目，其他操作等下次成功再做
        events = [e for e in before if e["id"] not in withdrawn]
        require(len(events) < len(before), "所有來源皆失敗，保留原站")
    else:
        by_id = {
            e["id"]: e for e in before
            if e["origin"] == "automatic" and results[e["source"]][0] != "ok"
        }
        for _, _, updates in results.values():
            by_id.update((e["id"], e) for e in updates)
        for event in manual:
            old = by_id.get(event["id"])
            if not old or event["checkedAt"] >= old["checkedAt"]:
                by_id[event["id"]] = event
        cutoff = timestamp(generated).astimezone(TAIPEI).date() - timedelta(days=30)
        events = [e for key, e in by_id.items() if key not in withdrawn and retained(e, cutoff)]
        events.sort(key=lambda e: e["id"])

    counts = Counter(e["source"] for e in events)
    reports = []
    for key, (status, success, _) in results.items():
        source = SOURCES[key]
        reports.append({
            "id": key, "name": source.name, "url": source.url, "status": status,
            "lastSuccessAt": success or last.get(key), "count": counts[key],
        })
    snapshot = {"version": 1, "generatedAt": generated, "sources": reports, "events": events}
    validate_snapshot(snapshot)
    return snapshot
