#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_oslog_missing_strings import scan, clean_uuid

class MissingOSLogStringsTests(unittest.TestCase):
    def test_missing_uuid_and_dsc_counts(self):
        uuid="12"+"AB"*15
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"local.jsonl"
            p.write_text("\n".join(json.dumps(x) for x in [
                {"timestamp":"2026-11-12T17:01:00Z","subsystem":"com.apple.AppleMediaServices",
                 "message":"Failed to get string message from UUIDText file: "+uuid},
                {"timestamp":"2026-11-12T17:02:00Z","subsystem":"com.apple.StoreKit",
                 "message":"Unknown shared string message"},
                {"timestamp":"2026-11-12T17:03:00Z","subsystem":"com.apple.commcenter",
                 "message":"Unknown shared string message"},
                {"timestamp":"2026-11-12T19:03:00Z","subsystem":"com.apple.AppleMediaServices",
                 "message":"Failed to get string message from UUIDText file: "+uuid},
            ])+"\n")
            r=scan(p,{"created_utc":"2026-11-12T17:05:00Z"})
        self.assertEqual(r["counts"]["missing_uuid_messages"],1)
        self.assertEqual(r["counts"]["interesting_unknown_shared_messages"],1)
        self.assertEqual(r["missing_uuid_top"][0]["uuid"],uuid)
        self.assertEqual(r["apple_unknown_shared_subsystems"],{"com.apple.StoreKit":1})
        self.assertTrue(r["tablet_contacted"] is False)

    def test_reject_bad_uuid(self):
        self.assertIsNone(clean_uuid("../../fake"))
        self.assertIsNone(clean_uuid("j"*32))
        self.assertEqual(clean_uuid("aa"*16),"AA"*16)

if __name__=="__main__":
    unittest.main()
