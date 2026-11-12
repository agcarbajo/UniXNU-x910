#!/usr/bin/env python3
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sys import path as sys_path
sys_path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_amsengagementd_live import discover_matching_entries, remote_plist


class LiveAuditTests(unittest.TestCase):
    def test_directory_matches_are_bounded_and_redacted(self):
        raw = "\n".join([
            "- 16384 amsengagementd",
            "d 4096 com.apple.xpc.amsengagementd",
            "- 2500 unrelatedAppleAccountToken",
            "trash", "- 400 com.apple.amsengagementd.plist",
        ])
        out = discover_matching_entries(raw)
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0]["filename"], "amsengagementd")
        self.assertTrue(out[1]["is_directory"])
        self.assertNotIn("unrelatedAppleAccountToken", json.dumps(out))

    def test_only_fixed_plist_paths_allowed(self):
        with tempfile.TemporaryDirectory() as t:
            with patch("x910_amsengagementd_live.subprocess.run") as fake:
                out = remote_plist("127.0.0.1", "/tmp/com.apple.untrusted.plist", Path(t))
                self.assertFalse(out["downloaded"])
                fake.assert_not_called()


if __name__ == "__main__":
    unittest.main()
