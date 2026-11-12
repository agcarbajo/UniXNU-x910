#!/usr/bin/env python3
"""Static regression test for safe TWRP ESP read-only mount cleanup."""
from pathlib import Path
import unittest

SOURCE=Path(__file__).resolve().parents[1]/"x910_services_preflight.py"

class PreflightUnmountTests(unittest.TestCase):
    def test_leave_cwd_then_unmount_after_hashing(self):
        source=SOURCE.read_text()
        begin=source.index("P=/tmp/x910-github-preflight")
        end=source.index('"""',begin)
        block=source[begin:end]
        self.assertIn('if grep -q " $P " /proc/mounts',block)
        self.assertIn("trap 'cd /; umount",block)
        self.assertIn('cd "$P"',block)
        cleanup="cd /"+chr(10)+'umount "$P"'+chr(10)+"trap - EXIT"
        self.assertIn(cleanup,block)
        self.assertGreater(block.index(cleanup),block.index('sha256sum "$p"'))
        self.assertNotIn('mount -t vfat /dev/block/sda36',block)

if __name__=="__main__":
    unittest.main()
