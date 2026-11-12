import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from prepare_ramdisk_root_adt import add_ramdisk, decode


class RamdiskTreeTests(unittest.TestCase):
    def setUp(self):
        self.blob = (ROOT/'artifacts/xnu-owned-dram/kernel.macho.adt').read_bytes()

    def test_preserves_tree_and_adds_only_zero_placeholder(self):
        before = decode(self.blob)
        after = decode(add_ramdisk(self.blob))
        chosen = next(c for c in after[1] if dict(c[0]).get('name') == b'chosen\0')
        memory = next(c for c in chosen[1] if dict(c[0]).get('name') == b'memory-map\0')
        self.assertEqual(dict(memory[0])['RAMDisk'], bytes(16))
        memory[0].remove(('RAMDisk', bytes(16)))
        self.assertEqual(after, before)

    def test_rejects_existing_disk(self):
        with self.assertRaises(ValueError): add_ramdisk(add_ramdisk(self.blob))

    def test_rejects_truncation(self):
        with self.assertRaises(ValueError): add_ramdisk(self.blob[:-1])

    def test_rejects_trailing_data(self):
        with self.assertRaises(ValueError): add_ramdisk(self.blob+b'junk')


if __name__ == '__main__': unittest.main()
