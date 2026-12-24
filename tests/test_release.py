"""用離線替身驗證發布順序與版本，測試不需要 GitHub 憑證"""

import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from posters.registry import SOURCES
from scripts import release


def empty_snapshot(time):
    return json.dumps({
        "version": 1, "generatedAt": time, "events": [],
        "sources": [dict(id=s.id, name=s.name, url=s.url, count=0, status="ok", lastSuccessAt=time)
                    for s in SOURCES.values()],
    }, ensure_ascii=False).encode()


def prior_with_gift(data):
    state = json.loads(data)
    state["events"] = [{
        "id": "spot-one", "movie": "贈品測試", "gift": "限量海報", "week": 1,
        "start": None, "end": None, "dates": [], "venues": [], "sessions": None,
        "description": "贈送海報", "source": "spot", "origin": "automatic",
        "url": SOURCES["spot"].url, "image": None, "imageKind": None,
        "checkedAt": state["generatedAt"],
    }]
    next(row for row in state["sources"] if row["id"] == "spot")["count"] = 1
    return json.dumps(state).encode()


def original_catalog(data):
    state = json.loads(data)
    state["sources"] = [s for s in state["sources"] if s["id"] not in {"uch", "chiayi"}]
    return json.dumps(state).encode()


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        old_cwd = Path.cwd()
        self.addCleanup(os.chdir, old_cwd)
        os.chdir(tmp)
        self.enterContext(patch.dict(os.environ, {
            "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": "a" * 40, "GITHUB_OUTPUT": "out",
            "GITHUB_REPOSITORY": "example/cinema", "PREVIOUS_BLOB": "b" * 40,
        }))
        self.real_api = release.github
        self.enterContext(patch.object(release, "github", side_effect=self.request))
        self.main = "a" * 40
        self.blob = "b" * 40
        self.prior = empty_snapshot("2026-01-01T00:00:00Z")
        self.latest = empty_snapshot("2026-01-01T01:00:00Z")
        self.writes = []
        Path("site").mkdir()
        for name in release.ASSETS:
            (Path("site") / name).write_text(f"檔案 {name}")
        Path("incoming").mkdir()
        Path("incoming/data.json").write_bytes(self.latest)

    def request(self, path, payload=None):
        if path == "git/ref/heads/main":
            return {"object": {"sha": self.main}}
        if path == "contents/data.json?ref=snapshots":
            return {"sha": self.blob, "content": base64.b64encode(self.prior).decode(),
                    "type": "file", "encoding": "base64"}
        self.assertEqual(path, "contents/data.json")
        self.assertEqual(payload["branch"], "snapshots")
        self.assertEqual(payload["sha"], self.blob)
        self.writes.append(payload)
        self.prior = base64.b64decode(payload["content"])
        self.blob = "c" * 40
        return {"content": {"sha": self.blob}}

    def test_previous_write_and_guard_use_identical_json(self):
        release.previous()
        self.assertEqual(Path("previous/data.json").read_bytes(), self.prior)
        self.assertIn(f"blob={self.blob}", Path("out").read_text())
        Path("site/test.secret").write_text("不應發布")
        release.write()
        self.assertEqual(self.prior, self.latest)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual({p.name for p in Path("dist").iterdir()}, set(release.ASSETS) | {"data.json"})
        self.assertEqual(Path("dist/data.json").read_bytes(), self.latest)
        self.assertIn("digest=" + hashlib.sha256(self.latest).hexdigest(), Path("out").read_text())
        with patch.dict(os.environ, {"PUBLISHED_BLOB": self.blob}):
            release.guard()
            self.blob = "e" * 40
            with self.assertRaises(ValueError):
                release.guard()

    def test_automatic_runs_recheck_previous_after_another_run_publishes(self):
        # 排程進入時前版已過期，補位排到時必須讀取剛寫入且上線的新版本
        with patch.object(release, "utc_now", return_value="2026-01-01T01:12:00Z"), \
             patch.object(release, "public_data", return_value=self.latest) as online:
            with patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}):
                release.previous()
            self.assertNotIn("skip=true", Path("out").read_text())
            online.assert_not_called()
            release.write()
            for event, due in (("workflow_dispatch", "true"), ("schedule", "")):
                with self.subTest(event=event), patch.dict(os.environ, {
                    "GITHUB_EVENT_NAME": event, "ONLY_IF_DUE": due,
                }):
                    Path("out").write_text("")
                    release.previous()
                    self.assertIn("skip=true", Path("out").read_text().splitlines())
                    online.assert_called_with(hashlib.sha256(self.latest).hexdigest())
        self.assertEqual(len(self.writes), 1)

    def test_due_check_retries_unpublished_bytes_and_site_errors(self):
        with patch.object(release, "utc_now", return_value="2026-01-01T01:59:59Z"), \
             patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch", "ONLY_IF_DUE": "true"}):
            self.prior = self.latest
            for reply in (self.latest + b" ", b"stale", OSError(), release.http.client.HTTPException()):
                with self.subTest(reply=type(reply)), patch.object(release, "public_data", side_effect=[reply]):
                    Path("out").write_text("")
                    release.previous()
                    self.assertNotIn("skip=true", Path("out").read_text())
                    self.assertIn("blob=" + self.blob, Path("out").read_text())

    def test_push_manual_and_republish_always_run_but_conflicting_inputs_fail(self):
        with patch.object(release, "utc_now", return_value="2026-01-01T00:17:03Z"), \
             patch.object(release, "public_data", return_value=self.prior) as online:
            for event, republish in (("push", ""), ("workflow_dispatch", "false"), ("workflow_dispatch", "true")):
                with self.subTest(event=event, republish=republish), patch.dict(os.environ, {
                    "GITHUB_EVENT_NAME": event, "ONLY_IF_DUE": "false", "REPUBLISH": republish,
                }):
                    Path("out").write_text("")
                    release.previous()
                    self.assertNotIn("skip=true", Path("out").read_text())
                    self.assertIn("blob=" + self.blob, Path("out").read_text())
            with patch.dict(os.environ, {"ONLY_IF_DUE": "true", "REPUBLISH": "true"}):
                with self.assertRaises(ValueError):
                    release.previous()
            online.assert_not_called()

    def test_hourly_check_validates_before_requesting_public_bytes(self):
        with patch.object(release, "utc_now", return_value="2026-01-01T00:00:50Z"), \
             patch.object(release, "public_data") as online:
            for bad in (b"{}", b"{", self.latest, self.prior + b" " * release.MAX_BYTES,
                        self.prior.replace(b'"version": 1', b'"version": 1, "version": 1'),
                        self.prior.replace(b'"count": 0', b'"count": 1')):
                with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                    release.published_this_hour(bad)
            self.assertFalse(release.published_this_hour(original_catalog(self.prior)))
            with patch.object(release, "read_verified", return_value=([], {"spot-one"})):
                self.assertFalse(release.published_this_hour(prior_with_gift(self.prior)))
            online.assert_not_called()

    def test_hourly_check_queries_public_digest_without_github_credentials(self):
        digest = hashlib.sha256(self.prior).hexdigest()
        with patch.object(release, "utc_now", return_value="2026-01-01T00:59:59Z"), \
             patch.dict(os.environ, {"GH_TOKEN": "測試專用", "DIGEST": "d" * 64}), \
             patch("scripts.release.http.client.HTTPSConnection") as connect:
            conn = connect.return_value
            res = conn.getresponse.return_value.__enter__.return_value
            res.status = 200
            res.read.return_value = self.prior
            self.assertTrue(release.published_this_hour(self.prior))
            connect.assert_called_once_with("example.github.io", timeout=10)
            conn.request.assert_called_once_with("GET", "/cinema/data.json?rev=" + digest)
            res.read.assert_called_once_with(release.MAX_BYTES + 1)
            conn.close.assert_called_once()
            res.status = 404
            self.assertFalse(release.published_this_hour(self.prior))

    def test_hourly_check_uses_calendar_hour_including_rollover_during_read(self):
        data = empty_snapshot("2026-01-01T15:59:59Z")
        with patch.object(release, "public_data", return_value=data) as online, \
             patch.object(release, "utc_now", return_value="2026-01-01T16:00:00Z") as clock:
            self.assertFalse(release.published_this_hour(data))
            online.assert_not_called()
            clock.side_effect = ["2026-01-01T15:59:59Z", "2026-01-01T16:00:00Z"]
            self.assertFalse(release.published_this_hour(data))
            online.assert_called_once()

    def test_catalog_upgrade_and_retry_require_complete_new_data(self):
        self.prior = original_catalog(self.prior)
        release.previous()
        self.assertEqual(Path("previous/data.json").read_bytes(), self.prior)
        # 相同舊資料可原封重發，不能當成新一輪資料寫回
        release.DATA.write_bytes(self.prior)
        with patch.dict(os.environ, {"REPUBLISH": "true"}):
            release.write()
        self.assertEqual(Path("dist/data.json").read_bytes(), self.prior)
        release.DATA.write_bytes(original_catalog(self.latest))
        with self.assertRaises(ValueError):
            release.write()
        self.assertFalse(self.writes)
        release.DATA.write_bytes(self.latest)
        release.write()
        release.write()
        release.previous()
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(Path("previous/data.json").read_bytes(), self.latest)
        self.assertEqual(Path("dist/data.json").read_bytes(), self.latest)
        with patch.dict(os.environ, {"PREVIOUS_BLOB": self.blob}):
            release.DATA.write_bytes(original_catalog(empty_snapshot("2026-01-02T00:00:00Z")))
            with self.assertRaises(ValueError):
                release.write()
        self.assertEqual(len(self.writes), 1)

    def test_catalog_upgrade_rejects_incomplete_and_foreign_prior(self):
        old = json.loads(original_catalog(self.prior))
        full = json.loads(self.prior)["sources"]
        rows = old["sources"]
        new = next(row for row in full if row["id"] == "uch")
        extra = json.loads(prior_with_gift(self.prior))["events"][0] | {
            "source": "uch", "id": "uch-wrong", "url": new["url"],
        }
        for changes in (
            {"sources": rows[:-1]}, {"sources": rows + [new]},
            {"sources": rows[:-1] + [new]}, {"sources": rows[:-1] + [rows[0]]},
            {"sources": [rows[0] | {"url": new["url"]}] + rows[1:]},
            {"events": [extra]},
        ):
            self.prior = json.dumps(old | changes).encode()
            for action in (release.previous, release.write):
                with self.subTest(change=changes, action=action.__name__), self.assertRaises(ValueError):
                    action()
        self.assertFalse(self.writes)

    def test_catalog_upgrade_can_withdraw_during_full_outage(self):
        self.prior = original_catalog(prior_with_gift(self.prior))
        empty = json.loads(self.latest)
        for row in empty["sources"]:
            row.update(status="error", lastSuccessAt=None)
        release.DATA.write_bytes(json.dumps(empty).encode())
        with self.assertRaisesRegex(ValueError, "全敗"):
            release.write()
        with patch.object(release, "read_verified", return_value=([], {"spot-one"})):
            release.write()
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(json.loads(self.prior), empty)

    def test_old_main_and_other_branches_are_rejected(self):
        self.main = "d" * 40
        for fn in (release.previous, release.write, release.guard):
            with self.subTest(fn=fn.__name__), self.assertRaises(ValueError):
                fn()
        self.main = "a" * 40
        with patch.dict(os.environ, {"GITHUB_REF": "refs/heads/feat/old"}):
            with self.assertRaises(ValueError):
                release.write()
        self.assertEqual(self.writes, [])

    def test_conflict_or_invalid_file_never_replaces_previous(self):
        self.blob = "f" * 40
        with self.assertRaises(ValueError):
            release.write()
        self.blob = "b" * 40
        for bad in (b"{}", self.prior, b"bad", b"[]" * 600000):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                Path("incoming/data.json").write_bytes(bad)
                release.write()
        self.assertEqual(self.writes, [])

    def test_full_outage_requires_a_real_withdrawal(self):
        latest = json.loads(self.latest)
        for s in latest["sources"]:
            s["status"] = "error"
            s["lastSuccessAt"] = None
        latest["sources"][0]["status"] = "stopped"
        Path("incoming/data.json").write_text(json.dumps(latest))
        with self.assertRaisesRegex(ValueError, "全敗"):
            release.write()
        self.assertFalse(self.writes)

    def test_new_push_during_staging_stops_before_write(self):
        def newer_commit(data):
            self.main = "d" * 40
        with patch.object(release, "stage", side_effect=newer_commit):
            with self.assertRaisesRegex(ValueError, "主線已更新"):
                release.write()
        self.assertFalse(self.writes)

    def test_conflict_response_is_not_retried(self):
        with patch("scripts.release.http.client.HTTPSConnection") as connect, \
             patch.dict(os.environ, {"GH_TOKEN": "測試專用"}):
            connection = connect.return_value
            connection.getresponse.return_value.__enter__.return_value.status = 409
            with self.assertRaisesRegex(ValueError, "409"):
                self.real_api("contents/data.json", {"branch": "snapshots"})
            self.assertEqual(connection.request.call_count, 1)
            connection.close.assert_called_once()

    def test_link_cannot_add_files_to_pages(self):
        target = Path("site/app.js")
        target.unlink()
        target.symlink_to("../incoming/data.json")
        with self.assertRaises(ValueError):
            release.write()
        self.assertEqual(self.writes, [])

    def test_retry_after_failed_upload_and_republish_during_outage(self):
        self.prior = prior_with_gift(self.prior)
        offline = json.loads(self.latest)
        for row in offline["sources"]:
            row.update(status="error", lastSuccessAt="2026-01-01T00:00:00Z")
        content = json.dumps(offline).encode()
        release.DATA.write_bytes(content)
        with patch.object(release, "read_verified", return_value=([], {"spot-one"})):
            release.write()
            self.assertEqual(self.prior, content)
            for mode in ("retry", "manual"):
                with self.subTest(mode=mode):
                    Path("dist/data.json").unlink(missing_ok=True)
                    Path("out").write_text("")
                    settings = {} if mode == "retry" else {"REPUBLISH": "true", "PREVIOUS_BLOB": self.blob}
                    with patch.dict(os.environ, settings):
                        release.write()
                    self.assertEqual(Path("dist/data.json").read_bytes(), content)
                    self.assertIn("blob=" + self.blob, Path("out").read_text())
                    self.assertIn("digest=" + hashlib.sha256(content).hexdigest(), Path("out").read_text())
            self.assertEqual(len(self.writes), 1)

    def test_republish_cannot_mutate_data_or_restore_withdrawn_events(self):
        with patch.dict(os.environ, {"REPUBLISH": "true"}):
            with self.assertRaises(ValueError):
                release.write()
            self.prior = prior_with_gift(self.prior)
            release.DATA.write_bytes(self.prior)
            with patch.object(release, "read_verified", return_value=([], {"spot-one"})):
                with self.assertRaisesRegex(ValueError, "下架"):
                    release.write()
        self.assertFalse(self.writes)
        self.assertFalse(Path("dist/data.json").exists())

    def test_retry_rejects_different_bytes_and_stale_main(self):
        release.write()
        release.DATA.write_bytes(self.latest + b" ")
        with self.assertRaises(ValueError):
            release.write()
        release.DATA.write_bytes(self.prior)
        self.main = "f" * 40
        with self.assertRaisesRegex(ValueError, "主線"):
            release.write()
        self.assertEqual(len(self.writes), 1)

    def test_new_release_can_recover_from_failed_deployment(self):
        release.write()
        with patch.dict(os.environ, {"PUBLISHED_BLOB": self.blob, "DIGEST": "0" * 64}):
            with patch.object(release, "public_data", return_value=b"stale"):
                with self.assertRaises(ValueError):
                    release.online(attempts=1)
        after = empty_snapshot("2026-01-01T02:00:00Z")
        Path("incoming/data.json").write_bytes(after)
        with patch.dict(os.environ, {"PREVIOUS_BLOB": self.blob}):
            release.write()
        with patch.dict(os.environ, {"PUBLISHED_BLOB": self.blob,
                                     "DIGEST": hashlib.sha256(after).hexdigest()}):
            release.guard()
            with patch.object(release, "public_data", side_effect=[OSError(), b"stale", after]), \
                 patch.object(release.time, "sleep") as delay:
                release.online(attempts=3)
                self.assertEqual(delay.call_count, 2)
        self.assertEqual(self.prior, after)
