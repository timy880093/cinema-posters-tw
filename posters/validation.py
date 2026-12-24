"""驗證官網欄位、前版快照與每次發布內容，未列入契約的欄位一律拒絕"""

import re
from collections import Counter
from datetime import date, datetime
from urllib.parse import unquote, urlsplit

from .registry import SOURCES, Source

MAX_BYTES = 900 * 1024
MAX_EVENTS = 700
MAX_PER_SOURCE = 256
# 舊名單只用於讀回已發布的檔案，不能依傳入檔自行推定哪些影城可缺
ORIGINAL_SOURCES = frozenset({
    "broadway", "vieshow", "showtimes", "ambassador", "sk", "miramar", "miranew",
    "in89", "venice", "spot", "mld", "taipei",
})
EVENT_FIELDS = set(
    "id source movie gift week start end dates venues sessions description "
    "url image imageKind checkedAt origin".split()
)
NON_TEXT = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]")


class DataError(ValueError):
    """只包含可安全公開的固定錯誤說明"""


def require(valid: bool, message: str) -> None:
    if not valid:
        raise DataError(message)


def text(value: object, limit: int) -> str:
    require(isinstance(value, str) and 0 < len(value) <= limit, "文字型別或長度有誤")
    require(value.strip() == value and not NON_TEXT.search(value), "不得含首尾空白或控制字元")
    return value


def check_url(source: Source, url: str, *, image: bool = False) -> None:
    text(url, 2048)
    require(not any(c.isspace() for c in url), "網址含空白")
    decoded = unquote(url, errors="strict")
    require("\\" not in decoded and not NON_TEXT.search(decoded), "網址含不合法字元")
    parts = urlsplit(url)
    # 以完整 authority 比對，同時拒絕帳密、非預期連接埠、尾點及相似子網域
    websites = {source.host, urlsplit(source.channel or source.url).netloc}
    allowed = parts.netloc in websites or (image and parts.netloc in source.image_hosts)
    require(parts.scheme == "https" and allowed, "網址不在此影城的 HTTPS 名單")


def timestamp(value: str) -> datetime:
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
    ) is not None, "需使用 UTC 秒級時間")
    return datetime.fromisoformat(value)


def calendar_day(value: str) -> date:
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ) is not None, "日期格式錯誤")
    return date.fromisoformat(value)


def event_source(event_id: str) -> str:
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", text(event_id, 160)) is not None,
            "事件識別碼格式錯誤")
    source_id = event_id.partition("-")[0]
    require(source_id in SOURCES, "事件識別碼的來源不明")
    return source_id


def validate_event(event: dict) -> None:
    require(isinstance(event, dict) and event.keys() == EVENT_FIELDS, "事件欄位錯誤")
    source_id = event_source(event["id"])
    require(source_id == event["source"], "事件與來源不符")
    require(event["origin"] in ("verified", "automatic"), "核對方式錯誤")
    timestamp(event["checkedAt"])
    for key in ("movie", "gift"):
        text(event[key], 240)
    text(event["description"], 1200)
    if event["sessions"] is not None:
        text(event["sessions"], 500)
    venues = event["venues"]
    require(isinstance(venues, list) and len(venues) <= 64, "分館格式或數量有誤")
    require(len({text(v, 120) for v in venues}) == len(venues), "分館重複")

    week = event["week"]
    require(week is None or (type(week) is int and week > 0), "週次必須是正整數")
    start, end = event["start"], event["end"]
    if start is not None:
        calendar_day(start)
    if end is not None:
        calendar_day(end)
    require(start is None or end is None or start <= end, "適用日期逆序")
    days = event["dates"]
    require(isinstance(days, list) and len(days) <= 366, "指定日期格式或數量有誤")
    for day in days:
        calendar_day(day)
        require((start is None or day >= start) and (end is None or day <= end), "指定日越界")
    require(days == sorted(set(days)), "指定日期必須依序且不重複")

    source = SOURCES[source_id]
    check_url(source, event["url"])
    if event["image"] is None:
        require(event["imageKind"] is None, "未提供圖片時不應指定圖種")
    else:
        check_url(source, event["image"], image=True)
        require(event["imageKind"] in ("gift", "announcement", "movie"), "圖種錯誤")


def validate_snapshot(snapshot: dict, *, allow_original: bool = False) -> None:
    require(isinstance(snapshot, dict) and snapshot.keys() ==
            {"version", "generatedAt", "sources", "events"}, "快照欄位錯誤")
    require(type(snapshot["version"]) is int and snapshot["version"] == 1, "版本不符")
    generated = snapshot["generatedAt"]
    timestamp(generated)

    events = snapshot["events"]
    require(isinstance(events, list) and len(events) <= MAX_EVENTS, "事件格式或數量有誤")
    for event in events:
        validate_event(event)
        require(event["checkedAt"] <= generated, "活動核對時間晚於快照")
    require(len({e["id"] for e in events}) == len(events), "重複事件識別碼")
    counts = Counter(e["source"] for e in events)
    reports = snapshot["sources"]
    require(isinstance(reports, list), "來源清單格式錯誤")
    expected = SOURCES.keys()
    if allow_original and len(reports) == len(ORIGINAL_SOURCES):
        expected = ORIGINAL_SOURCES
    require(len(reports) == len(expected) and counts.keys() <= expected, "來源清單不完整")
    seen = set()
    for report in reports:
        require(isinstance(report, dict) and report.keys() ==
                {"id", "name", "url", "status", "lastSuccessAt", "count"}, "來源欄位錯誤")
        key = text(report["id"], 32)
        require(key in expected and key not in seen, "未知或重複的來源")
        seen.add(key)
        source = SOURCES[key]
        require(report["url"] == source.url and report["name"] == source.name, "來源資料不符")
        require(report["status"] in ("ok", "partial", "error", "stopped"), "更新結果錯誤")
        last = report["lastSuccessAt"]
        if last is not None:
            timestamp(last)
            require(last <= generated, "來源成功時間晚於快照")
        else:
            require(report["status"] != "ok", "成功來源缺少時間")
        count = report["count"]
        require(type(count) is int and counts[key] == count <= MAX_PER_SOURCE, "來源筆數有誤")
