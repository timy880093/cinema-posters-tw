from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from posters.__main__ import main
from posters.pipeline import refresh
from posters.registry import SOURCES
from posters.validation import MAX_BYTES, validate_snapshot


TIME = "2026-12-21T16:00:00Z"
LATER = "2026-12-21T17:00:00Z"


def activity(key="spot-first", **overrides):
    return {
        "id": key, "movie": "春節特映", "gift": "新春海報", "week": None,
        "start": None, "end": None, "dates": [], "venues": [],
        "sessions": None, "description": "兌換新春海報一張",
        "url": SOURCES[key.partition("-")[0]].url, "image": None, "imageKind": None,
        **overrides,
    }


def verified(key="spot-extra", when=TIME, **overrides):
    return activity(key, source="spot", origin="verified", checkedAt=when, **overrides)


def report(snapshot, source="spot"):
    return next(row for row in snapshot["sources"] if row["id"] == source)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.answers = {"spot": ([activity()], True)}
        self.now = self.enterContext(patch("posters.pipeline.utc_now", return_value=TIME))
        self.enterContext(patch("posters.__main__.utc_now", self.now))
        self.enterContext(patch("posters.pipeline.load_collector", self.fake))

    def fake(self, source):
        def collect(fetch, today):
            if source.id not in self.answers:
                raise TimeoutError("不可公開的回應內容")
            return self.answers[source.id]
        return collect

    def run_round(self, previous=None, *, manual=(), withdrawn=()):
        with redirect_stderr(StringIO()) as errors:
            result = refresh(previous, list(manual), set(withdrawn))
        self.assertNotIn("不可公開的回應內容", errors.getvalue())
        validate_snapshot(result)
        return result

    def test_cold_start_partial_update_and_confirmed_empty(self):
        self.answers["spot"] = ([activity(), activity("spot-second")], True)
        first = self.run_round()
        self.assertEqual(report(first)["lastSuccessAt"], TIME)
        self.assertEqual(report(first)["count"], 2)
        self.assertEqual(report(first, "ambassador")["status"], "error")
        self.assertIsNone(report(first, "ambassador")["lastSuccessAt"])
        self.now.return_value = LATER
        self.answers["spot"] = ([activity(gift="修正版"), activity("spot-third")], False)
        second = self.run_round(first)
        events = {row["id"]: row for row in second["events"]}
        self.assertEqual(events["spot-first"]["gift"], "修正版")
        self.assertEqual(events["spot-first"]["checkedAt"], LATER)
        self.assertEqual(events["spot-second"]["checkedAt"], TIME)
        self.assertEqual(events["spot-third"]["checkedAt"], LATER)
        self.assertEqual(report(second)["status"], "partial")
        self.assertEqual(report(second)["lastSuccessAt"], TIME)
        self.assertEqual(report(second)["count"], 3)
        self.assertEqual(first["events"][0]["gift"], "新春海報")
        self.answers["spot"] = ([], True)
        third = self.run_round(second)
        self.assertEqual(third["events"], [])
        self.assertEqual(report(third)["status"], "ok")
        self.assertEqual(report(third)["lastSuccessAt"], LATER)

    def test_invalid_source_cannot_overwrite_previous_or_other_sources(self):
        first = self.run_round()
        self.now.return_value = LATER
        self.answers["ambassador"] = ([activity("ambassador-new")], True)
        for answer in (
            ([], False), ([activity(), activity()], True),
            ([activity(), activity("spot-bad", week="X")], True),
            ([activity("ambassador-new")], True), ([], "ok"),
            ([activity(origin="verified")], True),
        ):
            with self.subTest(answer=answer):
                self.answers["spot"] = answer
                second = self.run_round(first)
                self.assertEqual(report(second)["status"], "error")
                self.assertEqual(report(second)["lastSuccessAt"], TIME)
                self.assertIn(first["events"][0], second["events"])
                self.assertEqual(report(second, "ambassador")["count"], 1)

    def test_unsafe_image_removed_and_event_kept(self):
        self.answers["spot"] = ([activity(image="http://127.0.0.1/x", imageKind="gift")], True)
        result = self.run_round()
        self.assertIsNone(result["events"][0]["image"])
        self.assertIsNone(result["events"][0]["imageKind"])

    def test_manual_entries_rebuilt_and_conflicts_by_time(self):
        fixed = verified("spot-first", movie="修正版")
        first = self.run_round(manual=[fixed, verified()])
        self.assertIn(fixed, first["events"])
        self.assertEqual(len(first["events"]), 2)
        self.now.return_value = LATER
        second = self.run_round(first, manual=[fixed])
        self.assertEqual(len(second["events"]), 1)
        self.assertEqual(second["events"][0]["origin"], "automatic")
        self.answers = {"ambassador": ([], True)}
        third = self.run_round(second, manual=[fixed])
        self.assertEqual(third["events"], second["events"])
        self.assertEqual(self.run_round(first)["events"], [])

    def test_all_failed_only_explicit_removal_permitted(self):
        first = self.run_round(manual=[verified()])
        self.now.return_value = LATER
        self.answers.clear()
        for previous, ids in ((None, ()), (first, ()), (first, ("spot-other",))):
            with self.subTest(ids=ids), self.assertRaises(ValueError), redirect_stderr(StringIO()):
                self.run_round(previous, withdrawn=ids)
        second = self.run_round(first, manual=[verified("spot-brandnew")], withdrawn={"spot-first"})
        self.assertEqual(second["events"], [verified()])
        self.assertEqual(report(second)["status"], "error")
        self.assertEqual(report(second)["lastSuccessAt"], TIME)
        self.answers = {"spot": ([activity()], True)}
        third = self.run_round(second, manual=[verified("spot-first")], withdrawn={"spot-first"})
        self.assertEqual(third["events"], [])
        self.assertEqual(report(third)["count"], 0)

    def test_stopped_source_is_not_read_and_keeps_known_events(self):
        before = self.run_round()
        self.answers["venice"] = ([activity("venice-new")], True)
        before["events"].append(activity("venice-old", source="venice", origin="automatic", checkedAt=TIME))
        report(before, "venice").update(count=1, status="error", lastSuccessAt=TIME)
        self.now.return_value = LATER
        after = self.run_round(before)
        self.assertEqual({e["id"] for e in after["events"]}, {"spot-first", "venice-old"})
        self.assertEqual(report(after, "venice")["status"], "stopped")
        self.assertEqual(report(after, "venice")["lastSuccessAt"], TIME)
        # 停止同步的影城不能讓其他影城全數失敗時仍被當成有更新
        self.answers.clear()
        with self.assertRaisesRegex(ValueError, "所有來源皆失敗"):
            self.run_round(after)

    def test_30_days_in_taipei(self):
        self.answers["spot"] = ([
            activity("spot-keep", end="2026-11-22"),
            activity("spot-drop", end="2026-11-21"),
        ], True)
        records = [
            verified("spot-just", when="2026-11-21T16:00:00Z"),
            verified("spot-expired", when="2026-11-21T15:59:59Z"),
            verified("spot-later", when="2026-10-01T00:00:00Z", start="2026-12-24"),
        ]
        result = self.run_round(manual=records)
        self.assertEqual({row["id"] for row in result["events"]},
                         {"spot-keep", "spot-just", "spot-later"})

    def test_original_catalog_upgrades_without_losing_a_failed_source(self):
        before = self.run_round()
        before["sources"] = [s for s in before["sources"] if s["id"] not in {"uch", "chiayi"}]
        self.assertEqual(len(before["sources"]), 12)
        self.now.return_value = LATER
        self.answers = {"uch": ([activity("uch-next")], True)}
        with tempfile.TemporaryDirectory() as directory, patch(
                "posters.__main__.read_verified", return_value=([], set())), \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            previous = Path(directory) / "previous.json"
            output = Path(directory) / "new.json"
            previous.write_text(json.dumps(before))
            self.assertEqual(main(["--validate", str(previous)]), 0)
            args = ["--previous", str(previous), "--output", str(output)]
            self.assertEqual(main(args), 0)
            after = json.loads(output.read_bytes())
            validate_snapshot(after)
            self.assertEqual(len(after["sources"]), len(SOURCES))
            self.assertIn(before["events"][0], after["events"])
            self.assertEqual(report(after)["lastSuccessAt"], TIME)
            self.assertEqual(report(after, "uch")["count"], 1)
            self.assertIsNone(report(after, "chiayi")["lastSuccessAt"])
            self.assertEqual(report(after, "chiayi")["status"], "error")

            previous.write_text(json.dumps(before | {"sources": before["sources"][:-1]}))
            self.assertNotEqual(main(args), 0)
            self.assertEqual(json.loads(output.read_bytes()), after)

    def test_cli_distinguishes_reused_automatic_data_from_this_round(self):
        with tempfile.TemporaryDirectory() as directory, patch(
                "posters.__main__.read_verified", return_value=([verified()], set())):
            previous = Path(directory) / "previous.json"
            output = Path(directory) / "data.json"
            previous.write_text(json.dumps(self.run_round()))
            self.now.return_value = LATER
            self.answers = {"spot": ([activity("spot-next")], False), "ambassador": ([], True)}
            args = ["--previous", str(previous), "--output", str(output)]
            with redirect_stdout(StringIO()) as report, redirect_stderr(StringIO()):
                self.assertEqual(main(args), 0)
                self.assertIn("spot partial 本輪自動 1 筆，沿用自動 1 筆，人工 1 筆", report.getvalue())
            self.answers.pop("spot")
            with redirect_stdout(StringIO()) as report, redirect_stderr(StringIO()):
                self.assertEqual(main(args), 0)
                self.assertIn("spot error 本輪自動 0 筆，沿用自動 1 筆，人工 1 筆", report.getvalue())

    def test_validator_is_offline_and_needs_no_site_packages(self):
        self.now.return_value = "2020-01-01T00:00:00Z"
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory) / "data.json"
            site.write_text(json.dumps(self.run_round()))
            result = subprocess.run(
                [sys.executable, "-S", "-m", "posters", "--validate", str(site)],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("spot ok", result.stdout)

    def test_malformed_payload_limits_do_not_replace_existing_file(self):
        from posters.__main__ import write_snapshot
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory) / "data.json"
            site.write_text("先前有效資料")
            with self.assertRaises(ValueError):
                write_snapshot(site, {"content": "字" * (MAX_BYTES // 3)})
            self.assertEqual(site.read_text(), "先前有效資料")

    def test_cli_preserves_existing_file_and_detects_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            verified_dir = root / "verified"
            verified_dir.mkdir()
            output = root / "site" / "data.json"
            previous = root / "previous.json"
            removed = verified_dir / "withdrawn.json"
            removed.write_text("[]")
            manual = verified_dir / "spot.json"
            manual.write_text(json.dumps([verified()]))
            boot = ["--bootstrap", "--output", str(output)]
            update = ["--previous", str(previous), "--output", str(output)]
            self.enterContext(patch("posters.__main__.VERIFIED", verified_dir))
            self.enterContext(redirect_stderr(StringIO()))
            self.enterContext(redirect_stdout(StringIO()))
            self.assertEqual(main(boot), 0)
            self.assertEqual(main(["--validate", str(output)]), 0)
            original = output.read_bytes()
            self.assertEqual(len(json.loads(original)["events"]), 2)
            self.assertNotEqual(main(update), 0)
            for bad in (b"{}", b"{{", b'{"version":1,"version":2}', b"\xff", b" " * (MAX_BYTES + 1)):
                previous.write_bytes(bad)
                self.assertNotEqual(main(update), 0)
                self.assertNotEqual(main(["--validate", str(previous)]), 0)
                self.assertEqual(output.read_bytes(), original)
            previous.write_bytes(original)
            self.answers.clear()
            self.assertNotEqual(main(update), 0)
            self.assertEqual(output.read_bytes(), original)
            self.answers = {"ambassador": ([], True)}
            for invalid in ([verified(), verified()], [verified("spot-bad", week=-1)],
                            [verified("spot-bad", when="2028-01-01T00:00:00Z")], {}):
                manual.write_text(json.dumps(invalid))
                self.assertNotEqual(main(update), 0)
                self.assertEqual(output.read_bytes(), original)
            manual.unlink()
            removed.write_text('["unknown-id"]')
            self.assertNotEqual(main(update), 0)
            removed.write_text("[]")
            self.assertEqual(main(update), 0)
            self.assertEqual(len(json.loads(output.read_bytes())["events"]), 1)
