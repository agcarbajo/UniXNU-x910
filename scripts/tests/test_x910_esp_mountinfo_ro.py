#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_esp_mountinfo_ro import parse_mountinfo

class MountinfoTests(unittest.TestCase):
    def test_reports_only_esp_mounts_with_redacted_paths(self):
        raw=(
           "19 1 8:36 / /tmp/x910-gh-verify ro,relatime - vfat /dev/block/sda36 rw,errors=remount-ro\n"
           "20 1 8:36 / /mnt/sensitive/private rw,relatime - vfat /dev/block/sda36 rw\n"
           "21 1 8:37 / /tmp/private rw,relatime - ext4 /dev/block/sda37 rw\n")
        rows=parse_mountinfo(raw,"8:36")
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["target"],"tmp/x910-gh-verify")
        self.assertEqual(rows[0]["mount_mode"],"ro")
        self.assertEqual(rows[1]["target"],"/mnt")
        self.assertNotIn("sensitive",str(rows))
    def test_reject_bad_major_minor(self):
        self.assertEqual(parse_mountinfo("random text","foo"),[])
if __name__=="__main__":
    unittest.main()
