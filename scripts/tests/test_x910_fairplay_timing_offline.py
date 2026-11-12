#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_launchd_offline import analyze_events, timing_summary, _stamp


class FairplayTimingTests(unittest.TestCase):
    def test_correlates_label_events_without_exposing_messages(self):
        events = [
            (1.041, "inactive"), (1.0, "spawn"),
            (11.0, "spawn"), (11.039, "inactive"),
            (30.0, "other")]
        data = timing_summary(events)
        self.assertEqual(data["spawn_to_inactive_ms"]["count"], 2)
        self.assertEqual(data["spawn_to_spawn_seconds"]["median"], 10)
        self.assertEqual(data["status"], "CORRELATED_BY_LABEL_NOT_PID")

    def test_fallback_time_aliases_and_numeric_epochs(self):
        self.assertEqual(_stamp({"time":"2026-11-12 19:01:00.041 UTC"}),
                         _stamp({"datetime":"2026-11-12T19:01:00.041Z"}))
        self.assertEqual(_stamp({"timestamp":1794510060.041}), 1794510060.041)
        self.assertIsNone(_stamp({"timestamp":"unknown"}))

    def test_missing_timestamps_never_implies_success(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "logs.jsonl"
            p.write_text("\n".join(map(json.dumps, [
                {"timestamp":"2026-11-12T19:01:00.000Z", "message":"fairplayd.A2 spawned"},
                {"timestamp":"2026-11-12T19:01:00.041Z", "message":"fairplayd.A2 service inactive"},
                {"timestamp":"bad", "message":"fairplayd.A2 spawn"},
            ])) + "\n")
            result = analyze_events(p)
        self.assertEqual(result["counts"]["fairplay_spawn"], 2)
        self.assertEqual(result["timing"]["spawn_to_inactive_ms"]["count"], 1)
        self.assertEqual(result["timing"]["spawn_to_inactive_ms"]["median"], 41.0)
        self.assertNotIn("2026-11-12", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
