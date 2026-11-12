#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_uuid_priority import scan, uuid_clean, select_source


class UUIDPriorityTests(unittest.TestCase):
    def test_uuids_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "sample.jsonl"
            file.write_text(
                json.dumps({"timestamp": "2026-11-12T17:00:01.123Z",
                            "process_uuid": "01234567-89AB-CDEF-0123-456789ABCDEF",
                            "library_uuid": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
                            "process": "/usr/bin/amsaccountsd",
                            "boot_uuid": "sensitive boot id",
                            "message": "AMSBagNetworkTask secret=DO_NOT_EXPORT"}) + "\n" +
                json.dumps({"timestamp": "1970-01-01T00:00:10Z",
                            "process_uuid": "01234567-89AB-CDEF-0123-456789ABCDEF",
                            "message": "DO_NOT_EXPORT"}) + "\n"
            )
            result = scan(file, {"created_utc": "2026-11-12T16:57:00Z"})
            self.assertEqual(result["counts"]["in_capture_window"], 1)
            self.assertEqual(result["process_uuid_priority"][0]["uuid"],
                             "0123456789ABCDEF0123456789ABCDEF")
            self.assertEqual(result["process_uuid_priority"][0]["uuidtext_directory"], "01")
            self.assertEqual(result["generic_keyword_counts"]["AMSBagNetworkTask"], 1)
            self.assertEqual(result["process_name_counts"]["amsaccountsd"], 1)
            self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))
            self.assertNotIn("sensitive boot id", json.dumps(result))

    def test_prefers_latest_verified_decode_input(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(select_source(root))
            initial = root / "parsed-events-private.jsonl"
            latest = root / "parsed-events-uuidtext-private.jsonl"
            initial.write_text("{}\n")
            self.assertEqual(select_source(root), initial)
            latest.write_text("{}\n")
            self.assertEqual(select_source(root), latest)
            latest.unlink()
            latest.symlink_to(initial)
            self.assertEqual(select_source(root), initial)

    def test_uuid_validation(self):
        self.assertIsNone(uuid_clean("../some/uuid"))
        self.assertIsNone(uuid_clean("not a uuid"))
        self.assertEqual(uuid_clean("123456781234123412341234567890AB"),
                         "123456781234123412341234567890AB")


if __name__ == "__main__":
    unittest.main()
