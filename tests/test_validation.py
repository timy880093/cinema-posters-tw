import unittest

from posters.registry import SOURCES
from posters.validation import check_url, validate_event, validate_snapshot


def event(**changes):
    return {
        "id": "spot-holiday", "source": "spot", "movie": "冬季特映",
        "gift": "典藏海報", "week": 1,
        "start": "2026-12-22", "end": "2026-12-25",
        "dates": ["2026-12-22", "2026-12-25"], "venues": ["光點華山"],
        "sessions": None, "description": "特別場每張票附海報一張",
        "url": SOURCES["spot"].url,
        "image": "https://www.spot-hs.org.tw/images/gift.jpg", "imageKind": "gift",
        "origin": "verified", "checkedAt": "2026-12-21T01:04:05Z",
        **changes,
    }


class ValidationTests(unittest.TestCase):
    def test_official_urls(self):
        for source in SOURCES.values():
            check_url(source, source.url)
            for cdn in source.image_hosts:
                check_url(source, f"https://{cdn}/01.jpg", image=True)
                with self.assertRaises(ValueError):
                    check_url(source, f"https://{cdn}/01.jpg")

    def test_disallow_untrusted_urls_in_source_and_image(self):
        for url in (
            "http://www.spot-hs.org.tw/",
            "javascript:alert(1)",
            "https://127.0.0.1/",
            "https://www.spot-hs.org.tw.fake.example/",
            "https://www.spot-hs.org.tw@localhost/",
            "https://user:pw@www.spot-hs.org.tw/",
            "https://www.spot-hs.org.tw:8080/",
            "https://www.spot-hs.org.tw\\@localhost/",
            "https://www.spot-hs.org.tw/%0d%0aHeader",
            " https://www.spot-hs.org.tw/",
            "https://www.spot-hs.org.tw/\x00",
            "https://assets.showtimes.com.tw/gift.jpg",
            "https://www.spot-hs.org.tw/" + "x" * 2048,
            None,
        ):
            with self.subTest(url=url):
                for field in ("url", "image"):
                    with self.assertRaises(ValueError):
                        validate_event(event(**{field: url}))

    def test_valid_events(self):
        for changes in (
            {}, {"image": None, "imageKind": None, "week": None},
            {"start": None, "end": None, "dates": [], "venues": []},
            {"start": "2026-12-22", "end": None, "dates": []},
            {"start": "2028-02-29", "end": "2028-02-29", "dates": []},
        ):
            validate_event(event(**changes))

    def test_invalid_event_values(self):
        for changes in (
            {"start": "2026-02-29"}, {"start": "20261222"},
            {"dates": ["2026-12-25", "2026-12-22"]},
            {"dates": ["2026-12-21"]}, {"dates": ["2026-12-26"]},
            {"dates": ["2026-12-22"] * 2},
            {"dates": [None]}, {"dates": [], "end": "2025-01-01"},
            {"id": "other-one"}, {"id": "spot-"}, {"source": "another"},
            {"imageKind": None}, {"imageKind": "unknown"},
            {"checkedAt": "2026-12-21T01:04:05+00:00"},
            {"checkedAt": "2026-12-21T24:04:05Z"},
            {"week": 0}, {"week": -1}, {"week": True}, {"week": 2.1},
            {"origin": "unverified"}, {"gift": ""}, {"extra": "data"},
            {"movie": "空\n白"}, {"movie": "字" * 241}, {"movie": "\ud800"},
            {"description": "\u202e錯置"}, {"description": " "},
            {"venues": "華山"}, {"venues": ["甲", "甲"]}, {"venues": [None]},
            {"sessions": {}}, {"sessions": ""},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_event(event(**changes))

    def test_snapshot_requires_matching_counts_and_unique_ids(self):
        now = "2026-12-21T02:00:00Z"
        sources = [
            {"id": s.id, "name": s.name, "url": s.url, "status": "ok",
             "lastSuccessAt": now, "count": int(s.id == "spot")}
            for s in SOURCES.values()
        ]
        good = {"version": 1, "generatedAt": now, "sources": sources, "events": [event()]}
        validate_snapshot(good)
        for changes in (
            {"version": True}, {"version": 2}, {"events": []},
            {"events": [event()] * 2}, {"sources": sources[1:]},
            {"sources": sources[1:] + [sources[-1]]},
            {"events": [event(checkedAt="2027-01-01T00:00:00Z")]},
            {"sources": [sources[0] | {"count": False}] + sources[1:]},
            {"sources": [sources[0] | {"status": "ok", "lastSuccessAt": None}] + sources[1:]},
            {"sources": [sources[0] | {"url": "https://evil.example"}] + sources[1:]},
            {"sources": [sources[0] | {"name": "其他"}] + sources[1:]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_snapshot(good | changes)
