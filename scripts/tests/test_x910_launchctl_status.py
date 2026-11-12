#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_launchd_live import parse_launchctl_status


class LaunchctlMetadataTests(unittest.TestCase):
    def test_status_redacted(self):
        raw="""system/com.apple.fairplayd.A2 = {
        state = waiting
        runs = 39
        last exit code = 0
        service = com.apple.fairplayd.xpc
        account=secret-apple-id@private.invalid
        }"""
        val=parse_launchctl_status(raw)
        self.assertEqual(val["state"],"waiting")
        self.assertEqual(val["runs"],39)
        self.assertEqual(val["last_exit_code"],0)
        self.assertEqual(val["known_fairplay_mach_names"],["com.apple.fairplayd.xpc"])
        self.assertNotIn("secret-apple-id",json.dumps(val))

    def test_nonworking_launchctl_is_not_interpreted_as_service_exit(self):
        val=parse_launchctl_status("Could not find service on domain")
        self.assertTrue(val["job_not_found"])
        self.assertNotIn("last_exit_code",val)
        self.assertFalse(val["known_fairplay_mach_names"])


if __name__=="__main__":
    unittest.main()
