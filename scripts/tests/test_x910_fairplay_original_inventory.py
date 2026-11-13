#!/usr/bin/env python3
import plistlib
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_original_inventory import safe_original_plist,scan

class OriginalFairPlayInventoryTests(unittest.TestCase):
    def test_plist_redacts_command_args_and_only_keeps_known_services(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"com.apple.fairplayd.A2.plist"
            path.write_bytes(plistlib.dumps({
                "ProgramArguments":["/usr/libexec/fairplayd.A2","--credential=SECRET"],
                "KeepAlive":True,
                "MachServices":{"com.apple.fairplayd":True,
                                "com.apple.secret-token-abcdef":True}
            }))
            x=safe_original_plist(path)
            self.assertEqual(x["program_basename"],"fairplayd.A2")
            self.assertEqual(x["registered_services"],["com.apple.fairplayd"])
            self.assertNotIn("SECRET",str(x))

    def test_only_exact_basenames_are_discovered(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            (p/"fairplayd.A2").write_bytes(b"TEST")
            (p/"fairplayd.A2-copy").write_bytes(b"TEST")
            got=scan(p)
            self.assertEqual(len(got["files"]),1)
            self.assertEqual(got["files"][0][0],"fairplayd.A2")

if __name__=="__main__":
    unittest.main()
