#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_apple_oslog_triage import classify, scan, redacted_excerpt


class AppleOSLogTriageTests(unittest.TestCase):
    def test_targeted_ams_error(self):
        row={
            "timestamp":"2026-11-12T16:59:12Z",
            "subsystem":"com.apple.AppleMediaServices",
            "message":"AMSBagNetworkTask failed: NSURLErrorDomain -1200 request to https://example.invalid/path?token=PRIVATE_VALUE",
            "log_type":"Error",
        }
        kinds,bad=classify(row)
        self.assertTrue(bad)
        self.assertIn("bag",kinds)
        self.assertIn("network",kinds)
        sample=redacted_excerpt(row,kinds,bad)
        self.assertNotIn("PRIVATE_VALUE",json.dumps(sample))
        self.assertIn("[url]",sample["message_redacted"])

    def test_unrelated_system_failure_excluded(self):
        row={"subsystem":"com.apple.commcenter","message":"failed lookup service, error 3","log_type":"Error"}
        self.assertEqual(classify(row), ((),False))

    def test_parser_placeholder_is_not_apple_service_failure(self):
        from x910_apple_oslog_triage import is_decoder_gap
        rows = [
            {"subsystem": "com.apple.AppleMediaServices",
             "message": "Unknown shared string message", "log_type": "Error"},
            {"subsystem": "com.apple.StoreKit",
             "message": "Failed to get string message from UUIDText file: 93ABCDEF",
             "log_type": "Fault"},
        ]
        for row in rows:
            self.assertTrue(is_decoder_gap(row))
            kinds, failed = classify(row)
            self.assertTrue(kinds)
            self.assertFalse(failed)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "log.jsonl"
            stamp = "2026-11-12T17:01:00Z"
            path.write_text("\n".join(json.dumps({"timestamp": stamp, **row})
                                      for row in rows) + "\n")
            result = scan(path, {"created_utc":"2026-11-12T17:05:00Z"})
            self.assertEqual(result["decoder_gap_entries"], 2)
            self.assertEqual(result["decoded_service_entries"], 0)
            self.assertEqual(result["target_error_entries"], 0)

    def test_backtrace_with_unresolved_uuidtext_is_decoder_gap(self):
        from x910_apple_oslog_triage import is_decoder_gap
        event = {
            "timestamp": "2026-11-12T16:48:41Z",
            "subsystem": "com.apple.storekit",
            "log_type": "Fault",
            "message": (
                "Backtrace: \"[hex]\" +0x5783116 Failed to get string "
                "message from UUIDText file: [hex]"),
        }
        self.assertTrue(is_decoder_gap(event))
        kinds, error = classify(event)
        self.assertIn("storefront", kinds)
        self.assertFalse(error)

    def test_read_only_streaming_counts(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"data.jsonl"
            p.write_text("\n".join(map(json.dumps,[
                {"timestamp":"2026-11-12T17:01:01Z","subsystem":"com.apple.StoreKit","message":"storefront failed","log_type":"Error"},
                {"timestamp":"2026-11-12T17:01:02Z","subsystem":"com.apple.xpc","message":"error missing other xpc","log_type":"Error"},
                {"timestamp":"2026-11-12T17:01:03Z","subsystem":"com.apple.AppleMediaServices","message":"AMSBagNetworkTask completed","log_type":"Default"},
                {"timestamp":"2026-11-13T17:01:03Z","subsystem":"com.apple.Music","message":"Music failed","log_type":"Error"}
            ]))+"\n")
            result=scan(p,{"created_utc":"2026-11-12T17:00:00Z"})
        self.assertEqual(result["target_service_entries"],2)
        self.assertEqual(result["target_error_entries"],1)
        self.assertEqual(result["kind_event_counts"]["bag"],1)
        self.assertFalse(result["raw_messages_exported"])

if __name__=="__main__":
    unittest.main()
