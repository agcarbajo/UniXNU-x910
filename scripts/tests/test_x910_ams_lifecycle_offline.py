#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_ams_lifecycle_offline import analyze, classify


class AMSLifecycleOfflineTests(unittest.TestCase):
    def test_count_start_finish_and_unfinished_task_ids_without_raw_url(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test.jsonl"
            rows=[
                {"timestamp":"2026-11-12T19:03:59Z",
                 "subsystem":"com.apple.AppleMediaServices",
                 "log_type":"Default",
                 "message":"AMSBagNetworkTask [A476D151] Encoding request for URL: https://example.invalid/?token=SECRET"},
                {"timestamp":"2026-11-12T19:04:01Z",
                 "subsystem":"com.apple.AppleMediaServices",
                 "log_type":"Default",
                 "message":"AMSBagNetworkTask [A476D151] Finished request"},
                {"timestamp":"2026-11-12T19:04:02Z",
                 "subsystem":"com.apple.AppleMediaServices",
                 "message":"AMSBagNetworkTask [C321D577] Encoding request for URL: https://example.invalid"},
                {"timestamp":"2026-11-12T19:04:03Z",
                 "subsystem":"com.apple.AppStoreKit",
                 "log_type":"Error",
                 "message":"failed lookup: name = com.apple.xpc.amsengagementd, error 3"},
                {"timestamp":"2026-11-12T19:04:05Z",
                 "subsystem":"com.apple.AppleMediaServices",
                 "log_type":"Error",
                 "message":"Unknown shared string message"},
                {"timestamp":"2026-11-12T19:04:06Z",
                 "subsystem":"com.apple.CommCenter",
                 "message":"unrelated mobile radio error"},
            ]
            p.write_text("\n".join(map(json.dumps,rows))+"\n")
            inv={"created_utc":"2026-11-12T19:04:00Z"}
            result=analyze(p,inv)
        self.assertEqual(result["rows"]["service_related"],5)
        self.assertEqual(result["rows"]["decoder_placeholders"],1)
        self.assertEqual(result["bag_task_ids_observed"],2)
        self.assertEqual(result["bag_task_ids_start_without_finish_or_error"],1)
        self.assertEqual(result["bag_task_ids_start_with_finish"],1)
        self.assertEqual(result["roles"]["bag_start"],2)
        self.assertEqual(result["roles"]["bag_finish"],1)
        self.assertEqual(result["roles"]["xpc"],1)
        output=json.dumps(result)
        self.assertNotIn("SECRET",output)
        self.assertNotIn("example.invalid",output)
        self.assertIn("[url]",output)

    def test_unrelated_process_excluded(self):
        self.assertEqual(classify("com.apple.CommCenter","error launchd"),[])
        self.assertIn("fairplay",classify("com.apple.AppleMediaServices","fairplayd XPC available"))


if __name__=="__main__":
    unittest.main()
