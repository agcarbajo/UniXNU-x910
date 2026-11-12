#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_quality import scan, safe_snippet


class OSLogQualityTests(unittest.TestCase):
    def test_redaction_never_emits_urls_or_credentials(self):
        example = "AMSBagNetworkTask failed TLS connecting https://apple.example/test?code=SECRETCODE user test@example.com 192.168.2.3"
        result = safe_snippet(example)
        self.assertIn("[url]", result)
        self.assertIn("[email]", result)
        self.assertIn("[ip]", result)
        self.assertNotIn("SECRETCODE", result)
        self.assertNotIn("test@example.com", result)
        self.assertIsNone(safe_snippet("Authorization: Bearer session-content-secret"))

    def test_stream_metrics_and_keyword_sample(self):
        inv = {"created_utc": "2026-11-12T17:00:00Z"}
        rows = [
            {"timestamp":"2026-11-12T16:55:01Z",
             "process":"/usr/libexec/amsaccountsd", "message":"AMSBagNetworkTask Failed: TLS error 1200",
             "subsystem":"com.apple.AppleMediaServices", "log_type":"Error", "event_type":"Log"},
            {"timestamp":"2026-11-12T16:55:05Z", "process": "", "message": "",
             "process_uuid": "A"*32},
            {"timestamp":"2026-11-12T18:55:05Z", "process": "Music", "message":"fairplay not ready"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"log.jsonl"
            p.write_text("\n".join(map(json.dumps, rows))+"\n")
            report=scan(p,inv,with_previews=True)
        self.assertEqual(report["rows_total"],3)
        self.assertEqual(report["rows_in_window"],2)
        self.assertEqual(report["named_process_count"],1)
        self.assertEqual(report["interesting_process_count"],{"amsaccountsd":1})
        self.assertEqual(report["field_populated"]["process_uuid"],1)
        self.assertEqual(report["message_keyword_counts"]["applemediaservices"],1)
        self.assertEqual(report["message_keyword_counts"]["network_error"],1)
        self.assertEqual(report["sample_redacted_lines"][0]["process_label"],"amsaccountsd")

    def test_no_diagnostic_body_in_case_of_unrecognized(self):
        self.assertIsNone(safe_snippet("Refresh_token XXXXXXXXXXXXXXXXX"))
        self.assertIsNone(safe_snippet("account-token abc123"))


if __name__ == "__main__":
    unittest.main()
