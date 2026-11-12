#!/usr/bin/env python3
"""Static safety guard: original TWRP preflight must not leave ESP mounted."""
from pathlib import Path
import unittest

SRC=Path(__file__).resolve().parents[1]/"x910_services_preflight.py"

class PreflightUnmountTests(unittest.TestCase):
    def test_explicit_leave_cwd_then_unmount_after_hash_loop(self):
        s=SRC.read_text()
        start=s.index('P=/tmp/x910-github-preflight')
        end=s.index('"""',start)
        block=s[start:end]
        self.assertIn('if grep -q " $P " /proc/mounts',block)
        self.assertIn('trap \\'cd /; umount "$P" >/dev/null 2>&1 || true\\' EXIT',block)
        self.assertIn('cd "$P"',block)
        self.assertIn('cd /\\numount "$P"\\ntrap - EXIT',block)
        self.assertGreater(block.index('cd /\\numount "$P"'),
                           block.index('sha256sum "$p"'))
        self.assertNotIn('mount -t vfat /dev/block/sda36',block)

if __name__=="__main__":
    unittest.main()
