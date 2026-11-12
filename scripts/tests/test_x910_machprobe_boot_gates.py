#!/usr/bin/env python3
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_machprobe_boot_gates import menu_is_test_safeguarded


class BootGateTests(unittest.TestCase):
    def test_requires_12_minute_watchdog(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"menu.toml"
            path.write_text('id = "ipados27-test"\nargs = "x910-wdt-ping=720"\n')
            self.assertTrue(menu_is_test_safeguarded(path))
            path.write_text('id = "ipados27-test"\\nargs = "x910-wdt-ping=720 sheng-disable-watchdogd=1"\\n')
            self.assertTrue(menu_is_test_safeguarded(path))
            path.write_text('id = "ipados27-test"\nargs = "x910-wdt-ping=14400"\n')
            self.assertFalse(menu_is_test_safeguarded(path))
            path.write_text('id = "ipados27-test"\nargs = "x910-wdt-ping=720 x910-wdt-disable=1"\n')
            self.assertFalse(menu_is_test_safeguarded(path))


if __name__=="__main__":
    unittest.main()
