#!/usr/bin/env python3
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_native_log_compare import summarize_lines, native_archive


class NativeLogCompareTests(unittest.TestCase):
    def test_only_safe_counters(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "private.log"
            p.write_text("AppStore xpc error token DO_NOT_EXPORT\n"
                         "fairplayd.A2 launchd started\n")
            result = summarize_lines(p)
            self.assertEqual(result["lines_read"], 2)
            self.assertEqual(result["fairplay"], 1)
            self.assertEqual(result["xpc"], 1)
            self.assertNotIn("DO_NOT_EXPORT", str(result))

    def test_rejects_unbuilt_archive(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(native_archive(Path(d)))
            archive=Path(d) / "analysis-current.logarchive"
            archive.mkdir()
            (archive / "Persist").mkdir()
            self.assertEqual(native_archive(Path(d)), archive)


if __name__=="__main__":
    unittest.main()
