#!/usr/bin/env python3
from pathlib import Path
import json
import plistlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_amsengagementd_audit import inspect_plist, scan_source


class LaunchdAuditTests(unittest.TestCase):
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
