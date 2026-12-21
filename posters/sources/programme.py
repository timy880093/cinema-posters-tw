"""節目頁與活動公告共用的明載欄位"""

import re
from datetime import date
from hashlib import sha256
from unicodedata import normalize
from urllib.parse import urljoin

from ..registry import Source
from ..validation import check_url

_DAY = re.compile(r"(?<!\d)(?:(20\d\d)[./年-])?(\d{1,2})[./月-](\d{1,2})(?!\d)")
_SHORT_DAY = re.compile(r"日?\s*(?:\((?:週|星期)?[日一二三四五六天]\)\s*)?[、,]\s*(\d{1,2})(?![\d:])")


def period(raw: str, year: int | None) -> dict:
    """僅傳入公告的適用日期欄，不能夾帶售票時間或其他年份"""
    raw = normalize("NFKC", raw)
    found = list(_DAY.finditer(raw))
    if not found or not (year or found[0][1]):
        return dict(start=None, end=None, dates=[])
    days = []
    for index, match in enumerate(found):
        year = int(match[1] or year)
        month = int(match[2])
        days.append(date(year, month, int(match[3])).isoformat())
        # 只在下一個完整月日之前承接同月列舉，不能將「12/30、2」猜成下個月
        boundary = found[index + 1].start() if index + 1 < len(found) else len(raw)
        cursor = match.end()
        while short := _SHORT_DAY.match(raw, cursor, boundary):
            cursor = short.end()
            if not re.match(r"日?(?:\s|[、,(]|$)", raw[cursor:cursor + 2]):
                return dict(start=None, end=None, dates=[])
            try:
                day = date(year, month, int(short[1])).isoformat()
            except ValueError:
                return dict(start=None, end=None, dates=[])
            if day < days[-1]:
                return dict(start=None, end=None, dates=[])
            days.append(day)

    if days != sorted(days):
        raise ValueError("日期逆序或缺少跨年年份")
    separators = [raw[a.end():b.start()] for a, b in zip(found, found[1:])]
    interval = any(re.search(r"[-~至到–—]", s) for s in separators)
    if interval and len(days) != 2:
        raise ValueError("多組日期區間需分筆")
    end = None if len(days) == 1 and "起" in raw[found[0].end():] else days[-1]
    dates = sorted(set(days)) if len(days) > 1 and not interval else []
    return dict(start=days[0], end=end, dates=dates)


def week(text: str) -> int | None:
    match = re.search(r"(?:第\s*([0-9]{1,2}|[一二三四五六七八九十])|首)\s*[週周](?!年)",
                      normalize("NFKC", text))
    if not match:
        return None
    number = match[1] or "1"
    return int(number) if number.isdecimal() else "〇一二三四五六七八九十".index(number)


def picture(source: Source, base: str, src: str | None, kind: str) -> dict:
    if src:
        try:
            image = urljoin(base, src)
            check_url(source, image, image=True)
            return dict(image=image, imageKind=kind)
        except ValueError:
            pass
    return dict(image=None, imageKind=None)


def key(*parts: str) -> str:
    return sha256("\n".join(parts).encode()).hexdigest()[:16]


def result(events: list[dict], complete: bool):
    if not events and not complete:
        raise ValueError("來源未完整取得且無可信的局部結果")
    return events, complete
