#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_fairplay_launchd_live import (
    allowed_basename, disabled_state, parse_listing, read_contract)
from x910_fairplay_launchd_offline import parse_contract
import plistlib


class FairplayContractTests(unittest.TestCase):
    def test_allowlist_and_sanitize(self):
        self.assertTrue(allowed_basename("com.apple.fairplayd.A2.plist"))
        self.assertFalse(allowed_basename("../com.apple.fairplayd.A2.plist"))
        self.assertFalse(allowed_basename("com.apple.accountsd.plist"))
        self.assertFalse(allowed_basename("com.apple.fairplayd.A2.plist;rm"))
        raw = "- 1200 com.apple.fairplayd.A2.plist\n- 380 com.apple.accountsd.plist\n- 900 com.apple.fairplayd.A2.plist\n"
        self.assertEqual(parse_listing(raw), ["com.apple.fairplayd.A2.plist"])

    def test_disabled_status_strict(self):
        self.assertEqual(disabled_state(
            "jobs fairplay: 30 entries, 1 match: com.apple.fairplayd.A2=1"), "disabled")
        self.assertEqual(disabled_state(
            "jobs fairplay: 30 entries, 0 match:"), "not_in_disabled_list")
        self.assertEqual(disabled_state("com.apple.other=1"), "unverified")

    def test_plist_metadata_without_secrets(self):
        raw = plistlib.dumps({
            "Label": "com.apple.fairplayd.A2",
            "ProgramArguments": ["/usr/libexec/fairplayd.A2", "--unknown"],
            "KeepAlive": {"SuccessfulExit": False},
            "MachServices": {"com.apple.fairplayd": True},
            "EnvironmentVariables": {"DO_NOT_EXPORT_TOKEN": "private"}})
        r = parse_contract(raw)
        self.assertTrue(r["valid"])
        self.assertEqual(r["keep_alive"], "conditional")
        self.assertNotIn("private", json.dumps(r))
        self.assertNotIn("DO_NOT_EXPORT_TOKEN", json.dumps(r))

    def test_invalid_path_is_not_read(self):
        with tempfile.TemporaryDirectory() as d:
            with patch("x910_fairplay_launchd_live.subprocess.run") as run:
                r = read_contract("127.0.0.1", "/tmp/x.plist", Path(d))
                self.assertEqual(r["reason"], "not_allowlisted")
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
