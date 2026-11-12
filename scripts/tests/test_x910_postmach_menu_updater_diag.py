#!/usr/bin/env python3
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_postmach_menu_updater_diag import classify

class MenuUpdaterClassificationTests(unittest.TestCase):
    def test_only_fixed_categories_not_raw_logs(self):
        raw=("RuntimeError: unknown installed menu TOKEN123\n"
             "mount: Device or resource busy\n"
             "RESTORE-DONE\n")
        result=classify(raw)
        self.assertEqual(result["old_menu_unknown"],1)
        self.assertEqual(result["runtime_error"],1)
        self.assertEqual(result["restore_done_marker"],1)
        self.assertNotIn("TOKEN123",str(result))
if __name__=="__main__":
    unittest.main()
