#!/usr/bin/env python3
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_stable_helper_inventory import inspect_addon


class AddonTests(unittest.TestCase):
    def test_parses_only_approved_helper_entry(self):
        entries=[]
        for name,body in [("user/bin/x910-helper",b"TEST_TEST_HELPER"),
                          ("user/secret",b"NEVER_EXPORT")]:
            raw=(name+"\0").encode()
            compressed=zlib.compress(body)
            pad=lambda d:d+bytes(-len(d)%8)
            entries.append(struct.pack("<IIQQ",len(raw),0o755,len(body),len(compressed))
                           +pad(raw)+pad(compressed))
        data=b"NGPUADD2"+struct.pack("<IIQ",2,0,24+sum(map(len,entries)))+b"".join(entries)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"original.gpuaddon"
            path.write_bytes(data)
            report=inspect_addon(path,hashlib.sha256(data).hexdigest())
        self.assertEqual(report["status"],"COMPLETE")
        self.assertEqual(report["matching_helper_entries"][0]["entry"],"user/bin/x910-helper")
        self.assertEqual(len(report["matching_helper_entries"]),1)
        self.assertNotIn("NEVER_EXPORT",str(report))

    def test_rejects_unknown_hash(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"sample.gpuaddon"
            path.write_bytes(b"NGPUADD2"+bytes(50))
            report=inspect_addon(path,"0"*64)
        self.assertEqual(report["status"],"NOT_APPROVED_ADDON")


if __name__=="__main__":
    unittest.main()
