#!/usr/bin/env python3
"""Parser regression: do not leak Apple service URLs, tokens or account text."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_ams_observe import sanitized_oslog


class ParseOnly(unittest.TestCase):
    def test_sanitization_and_counts(self):
        sample = (
            "X910HELPER 1791000000.0 log event=1791000000.123456 "
            "process=amsaccountsd[71] type=0x400 source=proc_name "
            "subsystem=com.apple.ams category=general: "
            "AMSBagNetworkTask Encoding request for URL: "
            "https://example.invalid/?token=PRIVATE_SECRET\n"
            "X910HELPER 1791000001.0 log event=1791000001.123456 "
            "process=appstored[123] type=0x480 source=proc_name "
            "subsystem=com.apple.store category=general: "
            "NSURLError -1009 for account PERSONAL_EMAIL\n"
            "X910HELPER 1791000002.0 log event=1791000002.123456 "
            "process=unrelated[70] type=0x400 source=proc_name "
            "subsystem=other category=general: PRIVATE_UNRELATED\n"
            "X910HELPER 1791000003.0 oslog 18 s "
            "amsaccountsd,appstored flags 180: events 1000 lines 2\n"
        )
        result = sanitized_oslog(sample)
        output = json.dumps(result)
        self.assertEqual(result["filtered_event_lines"], 2)
        self.assertEqual(result["process_event_counts"], {
            "amsaccountsd": 1, "appstored": 1})
        self.assertEqual(result["category_counts"]["bag_task_start"], 1)
        self.assertEqual(result["category_counts"]["network_error"], 1)
        self.assertEqual(result["code_mentions_unverified"]["-1009"], 1)
        self.assertEqual(result["stream_counters"]["seen_by_stream"], 1000)
        for secret in ("PRIVATE_SECRET", "PERSONAL_EMAIL", "example.invalid", "PRIVATE_UNRELATED"):
            self.assertNotIn(secret, output)

    def test_full_stream_counters_no_sensitive_output(self):
        source = (
            "X910HELPER 1791000001.0 oslog entry type 480 pid 721 path@28 0xSECRET\n"
            "X910HELPER 1791000002.0 oslog 18 s Music,amsaccountsd flags 180: "
            "events 28833 lines 0 imagepath 0 proc_name 123 "
            "unresolved_pid 200 unknown_sampled 14 unknown_suppressed 186 "
            "name_mismatch 50 filtered 28300 bad_entry 20 bad_offset 12 "
            "bad_header 33 bad_timestamp 21 decode_error 7\n"
        )
        result = sanitized_oslog(source)
        counters = result["stream_counters"]
        self.assertEqual(counters["seen_by_stream"], 28833)
        self.assertEqual(counters["decoded_lines"], 0)
        self.assertEqual(counters["filtered"], 28300)
        self.assertEqual(counters["bad_timestamp"], 21)
        self.assertEqual(counters["unresolved_pid"], 200)
        self.assertEqual(counters["decode_error"], 7)
        self.assertEqual(result["entry_header_samples"],
                         [{"type_hex": "480", "path_offset": 28}])
        self.assertNotIn("SECRET", json.dumps(result))
        self.assertTrue(result["query_ok"])

    def test_empty_and_failure_without_raw_text(self):
        self.assertFalse(sanitized_oslog("")["query_ok"])
        out = sanitized_oslog("X910HELPER 1791000000.0 oslog: no stream (flags 180)")
        self.assertIsNone(out["stream_counters"])
        self.assertFalse(out["query_ok"])
        self.assertEqual(out["stream_error"], "no_stream")
        self.assertEqual(out["filtered_event_lines"], 0)
        self.assertNotIn("X910HELPER", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
