#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_pid_coverage import analysis,numeric_pid

class PIDCoverageTests(unittest.TestCase):
    def test_only_count_match_and_never_export_pid_or_secret(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"safe.jsonl"
            records=[
                {"message":"launchd spawned fairplayd.A2 pid 123456",
                 "pid":2,"process":"launchd","time":1790000000.0},
                {"message":"fairplayd.A2 initialized secret=DO_NOT_EXPORT",
                 "pid":123456,"process":"fairplayd.A2"},
                {"message":"fairplayd.A2 inactive",
                 "pid":2,"process":"launchd"},
                {"message":"unrelated private item", "pid":999},
            ]
            path.write_text("\n".join(json.dumps(x) for x in records)+"\n")
            result=analysis(path)
        self.assertEqual(result["counts"]["fairplay_label_rows"],3)
        self.assertEqual(result["distinct_spawn_pids_extracted"],1)
        self.assertEqual(result["spawn_pid_seen_in_event_metadata"],1)
        self.assertTrue(result["possible_pid_match"])
        self.assertNotIn("123456",json.dumps(result))
        self.assertNotIn("DO_NOT_EXPORT",json.dumps(result))

    def test_reject_non_numeric_or_bad_values(self):
        self.assertIsNone(numeric_pid(-1))
        self.assertIsNone(numeric_pid("acct-secret"))
        self.assertIsNone(numeric_pid(False))
        self.assertEqual(numeric_pid("123"),123)

if __name__=="__main__":
    unittest.main()
