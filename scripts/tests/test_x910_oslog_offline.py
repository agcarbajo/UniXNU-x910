#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_offline import digest, make_archive, summary_of_jsonl


class OfflineParserTests(unittest.TestCase):
    def test_streaming_summary_hides_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "events.jsonl"
            file.write_text(
                json.dumps({"timestamp": "2026-11-12T16:34:00Z",
                            "process": "/usr/bin/amsaccountsd",
                            "message": "TOKEN=PRIVATE_TEXT"}) + "\n" +
                json.dumps({"timestamp": "1970-01-01T00:00:10Z",
                            "process": "Music", "message": "PRIVATE_TEXT"}) + "\n"
            )
            s = summary_of_jsonl(file)
            self.assertEqual(s["counts"]["json_objects"], 2)
            self.assertEqual(s["counts"]["date_2026_11_12"], 1)
            self.assertEqual(s["counts"]["epoch_1970"], 1)
            self.assertEqual(s["interesting_process_counts"]["Music"], 1)
            self.assertEqual(s["interesting_process_counts"]["amsaccountsd"], 1)
            self.assertNotIn("PRIVATE_TEXT", json.dumps(s))

    def test_archive_includes_only_hashed_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            trace = directory / "Persist" / "0001.tracev3"
            trace.parent.mkdir()
            trace.write_bytes(b"SAFE-TRACE")
            tdir = directory / "timesync"
            tdir.mkdir()
            (tdir / "00.timesync").write_bytes(b"TIME")
            manifest = {"copies": [{
                "kind": "Persist", "name": trace.name,
                "bytes": trace.stat().st_size, "sha256": digest(trace)
            }, {
                "kind": "Persist", "name": "../bad.tracev3",
                "bytes": 1, "sha256": "X"
            }]}
            archive, included = make_archive(directory, manifest)
            self.assertEqual(len(included), 1)
            self.assertTrue((archive / "Persist/0001.tracev3").exists())
            self.assertTrue((archive / "timesync/00.timesync").exists())
            self.assertFalse((archive / "Persist/bad.tracev3").exists())


if __name__ == "__main__":
    unittest.main()
