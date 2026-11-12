#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_fairplay_proximity_offline import near_launch, analyze, event_kind, xpc_specificity


class FairPlayProximityTests(unittest.TestCase):
    def test_neighborhood_counts_never_export_raw_secrets(self):
        data = near_launch([10.0, 10.03, 20.0], [
            (9.9, "xpc_error", "launchd"),
            (10.1, "daemon_log", "fairplayd.A2"),
            (19.8, "bag_start", "amsaccountsd"),
            (20.3, "bag_other", "unresolved"),
        ])
        self.assertEqual(data["launch_anchors_after_200ms_dedup"], 2)
        self.assertEqual(data["neighbor_kind_counts"]["before.xpc_error"], 1)
        self.assertEqual(data["neighbor_kind_counts"]["after.daemon_log"], 1)
        self.assertNotIn("password", json.dumps(data).lower())

    def test_offline_realistic_minimal_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "events.jsonl"
            path.write_text("\n".join(json.dumps(x) for x in [
                {"time":1794510060.0, "message":"launchd fairplayd.A2 spawn", "process":"launchd"},
                {"time":1794510060.041, "message":"launchd fairplayd.A2 inactive", "process":"launchd"},
                {"time":1794510060.042, "message":"xpc transport error DO_NOT_EXPORT", "process":"appstored"},
                {"time":1794510061.0, "message":"unrelated secret password"},
            ]) + "\n")
            result = analyze(path)
        self.assertEqual(result["temporal"]["launch_anchors_after_200ms_dedup"], 1)
        self.assertEqual(result["rows"]["fairplay_inactive"], 1)
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))

    def test_specific_xpc_endpoint_failures_not_generic_log_noise(self):
        self.assertEqual(
            xpc_specificity("com.apple.fairplayd.xpc failed lookup error 3"),
            "fairplay.lookup_failed_phrase_code3_mentioned")
        self.assertEqual(
            xpc_specificity("mach-lookup com.apple.xpc.amsengagementd denied"),
            "amsengagement.lookup_failed_phrase")
        self.assertEqual(
            xpc_specificity("xpc connection interrupted"),
            "other_or_unknown.connection_lost_phrase")
        self.assertEqual(
            xpc_specificity("launchd fairplayd.A2 xpc service registered"),
            "fairplay_process.no_error_words")
        self.assertIsNone(xpc_specificity("fairplayd.A2 spawned with exit status 0"))

    def test_detailed_counter_is_safe_and_bounded(self):
        report=near_launch([5.0], [
            (4.9, "xpc_error", "launchd",
             "fairplay.lookup_failed_phrase_code3_mentioned",
             "com.apple.xpc.launchd"),
            (5.04, "xpc_other", "unresolved",
             "other_or_unknown.no_error_words", "unresolved"),
        ])
        events=report["neighbor_kind_counts"]
        self.assertEqual(events["before.xpc_detail.fairplay.lookup_failed_phrase_code3_mentioned"],1)
        self.assertEqual(events["before.subsystem.com.apple.xpc.launchd"],1)
        self.assertEqual(events["after.xpc_detail.other_or_unknown.no_error_words"],1)

    def test_kind_no_raw_data(self):
        self.assertEqual(event_kind("IOServiceOpen failed secret=ABC", "launchd"), "iokit_error")


if __name__ == "__main__":
    unittest.main()
