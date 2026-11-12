#!/usr/bin/env python3
from pathlib import Path
import plistlib
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_enable_amsengagementd import validate_plist_backup, LABEL

class EnableAmsTests(unittest.TestCase):
    def test_only_known_disabled_true(self):
        rec={LABEL:True,"com.apple.fairplayd.A2":False}
        n=validate_plist_backup(plistlib.dumps(rec,fmt=plistlib.FMT_BINARY))
        self.assertEqual(n,2)
        rec[LABEL]=False
        with self.assertRaises(ValueError):
            validate_plist_backup(plistlib.dumps(rec,fmt=plistlib.FMT_BINARY))
        rec.pop(LABEL)
        with self.assertRaises(ValueError):
            validate_plist_backup(plistlib.dumps(rec,fmt=plistlib.FMT_BINARY))

    def test_invalid_or_oversize_backup_blocked(self):
        for content in (b"", b"INVALID", b"z"*(2*1024*1024+1)):
            with self.assertRaises((ValueError,plistlib.InvalidFileException)):
                validate_plist_backup(content)

if __name__=="__main__":
    unittest.main()
