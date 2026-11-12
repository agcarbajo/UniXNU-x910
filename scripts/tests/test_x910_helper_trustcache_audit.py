#!/usr/bin/env python3
from pathlib import Path
import sys
import struct
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_helper_trustcache_audit import parse_trustcache


class TrustcacheTests(unittest.TestCase):
    def test_v1_and_sort_validation(self):
        a=b"A"*20
        b=b"B"*20
        header=struct.pack("<I16sI",1,b"0"*16,2)
        entry=lambda h:h+b"\x01\x00"
        report=parse_trustcache(header+entry(a)+entry(b))
        self.assertEqual(report["status"],"COMPLETE")
        self.assertEqual(report["entries_count"],2)
        self.assertTrue(report["sorted_by_cdhash"])
        self.assertEqual(report["hashes"][0],a)

    def test_unknown_layout_is_not_guessed(self):
        data=struct.pack("<I16sI",4,b"0"*16,1)+b"A"*22
        self.assertEqual(parse_trustcache(data)["status"],"UNKNOWN_LAYOUT")
        self.assertEqual(parse_trustcache(b"BAD")["status"],"BAD_SIZE")


if __name__=="__main__":
    unittest.main()
