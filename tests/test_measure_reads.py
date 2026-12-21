"""僅用本機測試檔，不呼叫外站"""

from contextlib import redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import measure_reads as measure


class MeasureTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in measure.FILES:
            (self.root / name).write_bytes(name.encode())

    def test_invalid_dist(self):
        data = self.root / "data.json"
        for kind in ("missing", "empty", "link", "directory"):
            with self.subTest(kind=kind):
                data.unlink(missing_ok=True)
                if kind == "empty":
                    data.touch()
                elif kind == "link":
                    data.symlink_to("index.html")
                elif kind == "directory":
                    data.mkdir()
                with self.assertRaises(ValueError):
                    measure.load(self.root)
        with self.assertRaises(ValueError):
            measure.load(Path("https://example.invalid/"))

    def test_only_published_assets_and_gzip(self):
        (self.root / ".env").write_text("不應讀取")
        assets = measure.load(self.root)
        self.assertEqual(len(assets), 5)
        for name, compressed in assets.items():
            self.assertEqual(gzip.decompress(compressed), name.encode())

    def test_loopback_and_size_estimates(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(measure.main(self.root), 0)
        size = sum(map(len, measure.load(self.root).values()))
        self.assertIn(str(100_000_000_000 // size), output.getvalue())
        self.assertIn("1000 次", output.getvalue())
        self.assertIn("錯誤 0", output.getvalue())

    def test_rejects_status_body_or_encoding_mismatch(self):
        response = Mock(status=200)
        response.read.return_value = b"expected"
        response.getheader.return_value = "gzip"
        self.assertTrue(measure.matches(response, b"expected"))
        self.assertFalse(measure.matches(response, b"different"))
        response.status = 503
        self.assertFalse(measure.matches(response, b"expected"))
        response.status = 200
        response.getheader.return_value = None
        self.assertFalse(measure.matches(response, b"expected"))

    def test_failure_exit_on_errors_or_excessive_bytes(self):
        with redirect_stdout(StringIO()), patch.object(measure, "benchmark") as bench:
            bench.return_value = ([], 1)
            self.assertEqual(measure.main(self.root), 1)
            bench.return_value = ([0.01] * 1000, 1)
            with patch.object(measure, "BUDGET", 1):
                self.assertEqual(measure.main(self.root), 1)
