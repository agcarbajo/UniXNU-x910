"""Host-only checks of the exact 24A446 volatile seed ownership routine."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SeedOwnerTests(unittest.TestCase):
    def test_selected_services_match_the_stock_24a446_directories(self):
        text = (ROOT / 'storage/X910SeedOwners.h').read_text()
        entries = re.findall(r'\{"(/private/var[^"]*)", (\d+), (\d+), 0([0-7]+)\}', text)
        self.assertEqual(len(entries), 23)
        selected = {
            int(i) for i in re.findall(r'1<<(\d+)', re.search(
                r'^#define X910_SERVICES (.+)$', text, re.M)[1])
        }
        self.assertEqual({entries[i] for i in selected}, {
            ('/private/var/Keychains', '64', '0', '755'),
            ('/private/var/installd', '33', '33', '755'),
            ('/private/var/networkd', '24', '24', '755'),
            ('/private/var/wireless', '25', '25', '755'),
            ('/private/var/db/fpsd', '501', '501', '750'),
        })

    def test_volatile_only_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / 'seed-owners'
            subprocess.run([shutil.which("clang") or "cc", "-O2", "-Wall", "-Werror",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-I", ROOT / 'storage', ROOT / 'storage/tests/test_seed_owners.c',
                            "-o", executable], check=True, timeout=30)
            subprocess.run([executable], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
