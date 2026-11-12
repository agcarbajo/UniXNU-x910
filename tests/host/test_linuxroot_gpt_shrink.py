"""Validate the exact Samsung GPT endpoint edit on its recorded metadata."""
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import shrink_x910_linuxroot as target

class LinuxrootGptShrinkTests(unittest.TestCase):
    def setUp(self):
        self.plan=json.loads((target.OUT/'plan.json').read_text())
        self.metadata=[{'name':m['name'],'lba':m['lba'],
                        'data':(target.OUT/(m['name']+'.before.bin')).read_bytes()}
                       for m in self.plan['metadata']]
        self.total=self.plan['total_bytes']

    def test_only_endpoint_and_crcs_change(self):
        changed=target.patch_metadata(self.total,self.metadata)
        before=target.evaluate(self.total,self.metadata)
        after=target.evaluate(self.total,changed)
        self.assertTrue(after['consistent'])
        expected=[{**p,'last_lba':target.NEW_LAST} if p['index']==35 else p
                  for p in before['primary']['partitions']]
        self.assertEqual(after['primary']['partitions'],expected)
        for a,b in zip(self.metadata,changed):
            self.assertEqual(a['lba'],b['lba'])
            if a['name'].endswith('header'):
                allow=set(range(16,20))|set(range(88,92))
                self.assertEqual(target.decode_header(a['data']),target.decode_header(b['data']))
            else:allow=set(range(34*128+40,34*128+48))
            differences={i for i,(x,y) in enumerate(zip(a['data'],b['data'])) if x!=y}
            self.assertTrue(differences and differences<=allow)
        self.assertEqual((target.OLD_LAST-target.NEW_LAST)*4096,128*1024**3)
        self.assertEqual(target.START+target.NEW_BLOCKS-1,target.NEW_LAST)

    def test_corrupt_preimage_rejected(self):
        damaged=[dict(m) for m in self.metadata]
        raw=bytearray(damaged[0]['data']);raw[16]^=1;damaged[0]['data']=bytes(raw)
        with self.assertRaises(ValueError):target.patch_metadata(self.total,damaged)

    def test_no_second_shrink(self):
        after=target.patch_metadata(self.total,self.metadata)
        with self.assertRaises(ValueError):target.patch_metadata(self.total,after)

    def test_reject_reversed_or_outside_endpoint(self):
        saved=target.NEW_LAST
        try:
            target.NEW_LAST=target.START-1
            with self.assertRaises(ValueError):target.patch_metadata(self.total,self.metadata)
        finally:target.NEW_LAST=saved

if __name__=='__main__':unittest.main()
