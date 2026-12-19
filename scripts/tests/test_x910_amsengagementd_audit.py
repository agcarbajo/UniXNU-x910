#!/usr/bin/env python3
from pathlib import Path
import json
import plistlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_amsengagementd_audit import inspect_plist, scan_source


class LaunchdAuditTests(unittest.TestCase):
    def test_clean_data_lite_policy_preserves_media_jobs(self):
        source = Path(__file__).resolve().parents[2] / "storage/BootWatchdogPolicy.c"
        policy = re.sub(r"//[^\n]*", "", source.read_text())
        definition = re.search(r'\blite_jobs\s*\[\s*\]\s*=\s*([^;]+);', policy)
        self.assertIsNotNone(definition)
        labels = "".join(re.findall(r'"([^"]*)"', definition[1])).split(",")
        self.assertIn("com.apple.photoanalysisd", labels)
        for job in ("com.apple.amsengagementd", "com.apple.adid", "com.apple.fairplayd.A2"):
            self.assertNotIn(job, labels)

    def test_read_exact_machservice_from_binary_launchagent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "System/Library/LaunchAgents"
            folder.mkdir(parents=True)
            file = folder / "com.apple.amsengagementd.plist"
            file.write_bytes(plistlib.dumps({
                "Label": "com.apple.amsengagementd",
                "ProgramArguments": [
                    "/System/Library/PrivateFrameworks/AppleMediaServicesUI.framework/amsengagementd"],
                "MachServices": {"com.apple.xpc.amsengagementd": True}},
                fmt=plistlib.FMT_BINARY))
            record = inspect_plist(file)
            self.assertTrue(record["valid"])
            self.assertTrue(record["exact_xpc_service_declared"])
            self.assertTrue(record["program_basename_is_amsengagementd"])
            scanned = scan_source("test", root)
            self.assertEqual(len(scanned["matches"]), 1)
            self.assertTrue(scanned["matches"][0]["launchd"]["exact_xpc_service_declared"])
            self.assertNotIn(str(root), json.dumps(scanned))

    def test_missing_and_bad_plists(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "com.apple.xpc.amsengagementd.plist"
            self.assertFalse(inspect_plist(path)["valid"])
            path.write_bytes(b"INVALID")
            self.assertFalse(inspect_plist(path)["valid"])


if __name__ == "__main__":
    unittest.main()
