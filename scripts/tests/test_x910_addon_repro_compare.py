#!/usr/bin/env python3
import struct
from pathlib import Path
import sys
import tempfile
import unittest
import zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_addon_repro_compare import entries,classify_name


class ReproTests(unittest.TestCase):
    def test_header_parse_and_safe_classification(self):
        content=b"some-example"
        raw=b"wifi-bin/x910-helper\0"
        payload=zlib.compress(content)
        pad=lambda x:x+bytes(-len(x)%8)
        data=(b"NGPUADD2"+struct.pack("<IIQ",1,0,
               24+24+len(pad(raw))+len(pad(payload)))+
               struct.pack("<IIQQ",len(raw),0o755,len(content),len(payload))+
               pad(raw)+pad(payload))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"candidate.gpuaddon"
            p.write_bytes(data)
            items=entries(p)
        self.assertEqual(len(items),1)
        self.assertEqual(classify_name(items[0][0]),"owned_helper")
        self.assertEqual(classify_name("addons/abc"),"other_addon_entry")

    def test_invalid_addon_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad"
            p.write_bytes(b"BAD")
            self.assertIsNone(entries(p))


if __name__=="__main__":
    unittest.main()
