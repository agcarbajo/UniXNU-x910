#!/usr/bin/env python3
"""Unit tests for bounded OSLog inventory parsing (no device connection)."""
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_selective_export import list_recent


class OSLogInventory(unittest.TestCase):
    @patch("x910_oslog_selective_export.base.remote_call")
    def test_safe_names_and_size(self, remote):
        remote.return_value = (
            True, "192.0.2.1",
            "host 192.0.2.1 | X910 remote ready\n"
            "X910HELPER 1794500000.0 lsdir /private/var/db/diagnostics/Persist .tracev3: "
            "3 | 0001.tracev3 12345 1794500000 | ../unsafe.tracev3 600 1794500001 "
            "| 0002.tracev3 7777 1794499990\n"
        )
        result = list_recent("192.0.2.1",
            "/private/var/db/diagnostics/Persist", ".tracev3")
        self.assertTrue(result["ok"])
        self.assertEqual(result["reported_total"], 3)
        self.assertEqual([x["name"] for x in result["entries"]],
                         ["0001.tracev3", "0002.tracev3"])
        self.assertEqual(result["entries"][0]["bytes"], 12345)

    @patch("x910_oslog_selective_export.base.remote_call")
    def test_invalid_response_fails_closed(self, remote):
        remote.return_value = (False, None, "TOKEN=should-never-be-copied")
        result = list_recent("192.0.2.1", "/private/var/db/diagnostics/Persist",
                             ".tracev3")
        self.assertFalse(result["ok"])
        self.assertEqual(result["entries"], [])
        self.assertNotIn("TOKEN", str(result))


if __name__ == "__main__":
    unittest.main()
