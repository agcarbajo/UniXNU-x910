#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_uuidtext_export import targets
from x910_oslog_uuidtext_offline import process, verify_metadata, persist_transition


class UUIDTextTests(unittest.TestCase):
    def test_target_paths_are_bounded_and_not_user_controlled(self):
        data = {"process_uuid_priority": [
            {"uuid": "12" + "A"*30, "events": 200},
            {"uuid": "../../../../danger", "events": 100}],
            "library_uuid_priority": [
                {"uuid": "45" + "B"*30, "events": 5}]}
        rows = targets(data)
        self.assertIn(("uuidtext", "12", "A"*30), rows)
        self.assertIn(("uuidtext", "45", "B"*30), rows)
        self.assertIn(("dsc", "dsc", "45" + "B"*30), rows)
        self.assertNotIn("danger", json.dumps(rows))
        self.assertLessEqual(len(rows), 40)

    def test_metadata_verified_by_sha_before_reuse(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            source = root / "uuidtext" / "12" / ("A" * 30)
            source.parent.mkdir(parents=True)
            source.write_bytes(b"UUIDTEXT_DUMMY")
            inv = {"copies": [{
                "folder": "12", "file": "A" * 30,
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "bytes": len(source.read_bytes())}]}
            (root / "uuidtext-inventory.json").write_text(json.dumps(inv))
            files, sig = verify_metadata(root)
            self.assertEqual(len(files), 1)
            self.assertEqual(len(sig), 64)
            source.write_bytes(b"CORRUPTED")
            files2, _ = verify_metadata(root)
            self.assertEqual(len(files2), 0)

    def test_quarterhour_status_comment_only_on_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertTrue(persist_transition({"status": "WAITING_UUIDTEXT"}, root))
            self.assertFalse(persist_transition({"status": "WAITING_UUIDTEXT"}, root))
            self.assertTrue(persist_transition({
                "status": "DECODE_COMPLETE", "verified_uuidtext_files": 3
            }, root))
            self.assertFalse(persist_transition({
                "status": "ALREADY_DECODED", "verified_uuidtext_files": 3
            }, root))

    def test_new_decoded_capture_changes_status_even_with_identical_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = "observe-20261112T170000Z"
            new = "observe-20261112T190352Z"
            state = {
                "status": "DECODE_COMPLETE",
                "source_path": str(root / old),
                "verified_uuidtext_files": 29,
                "verified_dsc_files": 1,
                "interesting_process_counts": {},
            }
            self.assertTrue(persist_transition(state, root))
            self.assertFalse(persist_transition(state, root))
            state2 = dict(state, status="ALREADY_DECODED",
                          source_path=str(root / new))
            self.assertTrue(persist_transition(state2, root))
            self.assertFalse(persist_transition(state2, root))

    def test_waits_offline_without_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("x910_oslog_uuidtext_offline.offline.best_inventory", return_value=None):
                res = process(Path(tmp))
            self.assertEqual(res["status"], "WAITING_TRACE_ARCHIVE")
            self.assertFalse(res["tablet_contacted"])


if __name__ == "__main__":
    unittest.main()
