#!/usr/bin/env python3
import json
import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_xpc_lookup_attribution_offline import (
    analyze, service_category, merged_windows, temporal_contrast,
    canonical_stamp, safe_known_name_tokens)


class AttributionTests(unittest.TestCase):
    def test_boot_clock_1970_does_not_poison_native_time(self):
        row={"timestamp":"1970-01-01T00:00:42Z","time":1794510060.25}
        self.assertEqual(canonical_stamp(row),1794510060.25)
        self.assertIsNone(canonical_stamp({"timestamp":"1970-01-01T00:00:42Z"}))
        self.assertEqual(temporal_contrast([1.0,1800000000.0],[1.2])["status"],
                         "TIME_DOMAIN_SPAN_TOO_WIDE")

    def test_safe_service_names_and_no_dynamic_labels(self):
        self.assertEqual(safe_known_name_tokens(
            "com.apple.xpc.launchd com.apple.fairplayd.xpc"),[
            "com.apple.fairplayd.xpc","com.apple.xpc.launchd"])
        self.assertNotIn("com.apple.user123",safe_known_name_tokens(
            "com.apple.user123 com.apple.serialnumber ABC"))

    def test_names_only_known_services_are_reported(self):
        self.assertEqual(service_category(
            "failed lookup com.apple.fairplayd.xpc error 3"),"fairplayd_xpc")
        self.assertEqual(service_category(
            "failed lookup com.apple.account-124908374983274 error 3"),
                         "other_apple_service_name")
        self.assertEqual(service_category("failed lookup error 3"),"no_literal_service_name")

    def test_rate_normalization_and_overlapping_windows(self):
        w=merged_windows([1.,1.2,5.])
        self.assertEqual(len(w),2)
        r=temporal_contrast([1.,5.],[0.9,1.1,3.0,5.0,5.4])
        self.assertEqual(r["inside_half_second_windows"],4)
        self.assertEqual(r["outside_half_second_windows"],1)
        self.assertGreater(r["inside_rate_per_second"],r["outside_rate_per_second"])

    def test_redaction_and_process_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"events.jsonl"
            records=[
                {"time":1794510060.0,"process":"launchd",
                 "message":"spawn fairplayd.A2"},
                {"time":1794510060.1,"process":"launchd",
                 "subsystem":"com.apple.xpc.launchd","log_type":"Error",
                 "message":"failed lookup com.apple.fairplayd.xpc error 3 password=SECRET"},
                {"time":1794510063.0,"process":"unknown",
                 "message":"spawn fairplayd.A2"},
                {"time":1794510063.3,"process":"AppStore",
                 "message":"xpc failed lookup error 3"},
            ]
            p.write_text("\n".join(json.dumps(x) for x in records)+"\n")
            r=analyze(p)
        self.assertEqual(r["counts"]["lookup_failed_code3"],2)
        self.assertEqual(r["counts"]["service.fairplayd_xpc"],1)
        self.assertEqual(r["counts"]["service.no_literal_service_name"],1)
        self.assertNotIn("SECRET",json.dumps(r))


if __name__=="__main__":
    unittest.main()
