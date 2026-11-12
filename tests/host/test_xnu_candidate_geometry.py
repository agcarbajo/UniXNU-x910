from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from inspect_xnu_candidate import inspect


class CandidateGeometryTests(unittest.TestCase):
    def setUp(self):
        self.data=bytearray((ROOT/'artifacts/handoff-probe/x910/handoff-probe.macho').read_bytes())

    def test_known_executed_fixture_accepted(self):
        self.assertTrue(inspect(self.data)['loader_geometry_passed'])

    def test_arm64e_rejected(self):
        struct.pack_into('<I',self.data,8,2)
        with self.assertRaisesRegex(ValueError,'arm64e'):inspect(self.data)

    def test_overlapping_segment_rejected(self):
        first=struct.unpack_from('<Q',self.data,32+24)[0]
        struct.pack_into('<Q',self.data,32+72+24,first)
        with self.assertRaisesRegex(ValueError,'Overlapping'):inspect(self.data)

    def test_non_executable_entry_rejected(self):
        struct.pack_into('<I',self.data,32+60,1)
        with self.assertRaisesRegex(ValueError,'executable'):inspect(self.data)

    def test_truncated_or_large_commands_rejected(self):
        struct.pack_into('<I',self.data,20,len(self.data)+8)
        with self.assertRaisesRegex(ValueError,'bounds'):inspect(self.data)


if __name__=='__main__':unittest.main()
