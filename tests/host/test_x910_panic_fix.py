"""Qualify the narrow board correction against the pinned source binary."""
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from prepare_x910_panic_fix import repair, START, END
from inspect_xnu_candidate import inspect

class PanicRegionFix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=(ROOT/'artifacts/xnu-macos/download/q2q-xnu-source-5/kernel.source.arm64.macho').read_bytes()
        g=inspect(cls.data)
        s=next(s for s in g['segments'] if s['base']<=START<s['base']+s['file_bytes'])
        cls.begin=s['file_offset']+START-s['base']

    def test_only_panic_entry_redirected_video_and_epilogue_preserved(self):
        result=repair(self.data,self.data)
        self.assertEqual(result[:self.begin+0x10],self.data[:self.begin+0x10])
        self.assertEqual(result[self.begin+0x18:],self.data[self.begin+0x18:])
        move,branch=struct.unpack_from('<II',result,self.begin+0x10)
        self.assertEqual(move,0x52800034)  # w20=1 required by the video tail
        imm=branch&0x3ffffff
        if imm&(1<<25):imm-=1<<26
        self.assertEqual(START+0x14+4*imm,START+0x94)
        self.assertEqual(branch>>26,0b000101)

    def test_changed_console_body_rejected(self):
        changed=bytearray(self.data)
        changed[self.begin+0x30]^=1
        with self.assertRaisesRegex(ValueError,'differs'):
            repair(bytes(changed),self.data)

if __name__=='__main__':unittest.main()
