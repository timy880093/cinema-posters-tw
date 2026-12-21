"""延後檢查不直接寫入快照或發布，所有網路請求使用替身"""

import unittest
from unittest.mock import patch

from scripts import hourly, release


class HourlyTests(unittest.TestCase):
    def setUp(self):
        self.head = "2" * 40
        self.workflows = []
        self.active = "active"
        self.calls = []

        def read(path):
            self.calls.append(path)
            if path == "actions/workflows/hourly.yml":
                return {"state": self.active}
            if path == "git/ref/heads/main":
                return {"object": {"sha": self.head}}
            if path == "actions/workflows/publish.yml/runs?branch=main&per_page=20":
                return {"workflow_runs": self.workflows}
            self.fail(path)

        self.enterContext(patch.object(release, "github", side_effect=read))
        self.current = self.enterContext(patch.object(release, "current_file", return_value=("a" * 40, b"data")))
        self.published = self.enterContext(patch.object(release, "published_this_hour", return_value=False))

    def decide(self, mode="live", slot="1", delay=3600):
        return hourly.decide(mode, slot, "1800000000", 1800000000 + delay)

    def test_invalid_mode_and_bounds_do_not_read_or_dispatch(self):
        for mode, slot in (("other", "1"), ("live", "0"), ("live", "25"), ("live", "2\n"),
                           ("live", "-3"), ("trial", "4"), ("fault", "5"), ("live", "1;2")):
            with self.subTest(mode=mode, slot=slot), self.assertRaises(ValueError):
                self.decide(mode=mode, slot=slot)
        for started in ("", "1800000001.0", "1800000000\n", "-3600", "0"):
            with self.subTest(started=started), self.assertRaises(ValueError):
                hourly.decide("live", "1", started, 1800003600)
        self.assertFalse(self.calls)

    def test_short_or_missing_timer_stops_the_slot(self):
        for mode, delay in (("live", -1), ("live", 30), ("live", 3599), ("trial", 59), ("fault", 59)):
            with self.subTest(mode=mode, delay=delay), self.assertRaises(ValueError):
                self.decide(mode=mode, delay=delay)
        self.assertFalse(self.calls)

    def test_trial_never_reads_or_dispatches_and_middle_failure_is_isolated(self):
        for slot in ("1", "2", "3"):
            self.assertEqual(self.decide("trial", slot, 60), "trial")
        self.assertEqual(self.decide("fault", "1", 60), "trial")
        with self.assertRaisesRegex(ValueError, "演練"):
            self.decide("fault", "2", 60)
        self.assertEqual(self.decide("fault", "3", 60), "trial")
        self.assertFalse(self.calls)
        self.current.assert_not_called()

    def test_disabled_while_waiting_stops_before_processing(self):
        self.active = "disabled_manually"
        self.assertEqual(self.decide(), "disabled")
        self.assertEqual(self.calls, ["actions/workflows/hourly.yml"])
        self.current.assert_not_called()

    def test_current_release_in_progress_prevents_a_second_dispatch(self):
        for status in ("waiting", "pending", "requested", "queued", "in_progress"):
            with self.subTest(status=status):
                self.workflows = [{"head_sha": self.head, "status": status}]
                self.assertEqual(self.decide(), "busy")
        self.current.assert_not_called()

    def test_obsolete_job_does_not_block_latest_main(self):
        self.workflows = [{"head_sha": "3" * 40, "status": "in_progress"}]
        self.assertEqual(self.decide(slot="24"), "dispatch")
        self.published.assert_called_once_with(b"data")

    def test_completed_release_requires_matching_public_data(self):
        self.workflows = [{"head_sha": self.head, "status": "completed", "conclusion": "failure"}]
        self.assertEqual(self.decide(), "dispatch")
        self.published.return_value = True
        self.assertEqual(self.decide(), "fresh")
        self.assertEqual(self.current.call_count, 2)

    def test_bad_source_data_never_authorizes_a_dispatch(self):
        self.published.side_effect = ValueError("無效前版")
        with self.assertRaisesRegex(ValueError, "無效前版"):
            self.decide()

    def test_bad_api_response_does_not_guess(self):
        self.workflows = None
        with self.assertRaises(ValueError):
            self.decide()
        self.current.assert_not_called()
