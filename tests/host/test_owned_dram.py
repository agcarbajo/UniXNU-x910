"""Exercise the actual loader C binder, including malformed ADTs and no writes."""
import ctypes
from pathlib import Path
import struct
import subprocess
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from make_x910_bootstrap_adt import node
from prepare_owned_dram_adt import add_owned_dram
from test_x910_bootstrap_adt import decode

class OwnedDram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out=ROOT/'artifacts/darwinboot-owned';out.mkdir(exist_ok=True)
        library=out/'libowned_dram.so'
        subprocess.run(['cc','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror',ROOT/'tests/owned_dram_host.c','-o',library],check=True)
        cls.lib=ctypes.CDLL(str(library))
        cls.lib.bind_owned.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint64,ctypes.c_uint64,ctypes.POINTER(ctypes.c_int)]
        cls.original=(ROOT/'artifacts/xnu-source-fixed/kernel.macho.adt').read_bytes()

    def bind(self,blob,base=0x88ba04000,size=0x20000000):
        data=ctypes.create_string_buffer(blob,len(blob));bound=ctypes.c_int()
        ok=self.lib.bind_owned(data,len(blob),base,size,ctypes.byref(bound))
        return bool(ok),bool(bound.value),data.raw

    def test_real_adt_runtime_values_follow_each_allocation(self):
        blob=add_owned_dram(self.original)
        for base in (0x88ba04000,0x900004000):
            ok,bound,result=self.bind(blob,base)
            self.assertTrue(ok and bound)
            chosen=decode(result)['/chosen']
            self.assertEqual(struct.unpack('<Q',chosen['dram-base'])[0],base)
            self.assertEqual(struct.unpack('<Q',chosen['dram-size'])[0],0x20000000)
            self.assertEqual(decode(result)['/cpus/cpu0'],decode(blob)['/cpus/cpu0'])

    def test_legacy_adt_unmodified(self):
        self.assertEqual(self.bind(self.original),(True,False,self.original))

    def test_nonzero_placeholder_rejected_without_partial_write(self):
        chosen=node('chosen',[('dram-base',struct.pack('<Q',1)),('dram-size',bytes(8)),('darwinboot-owned-dram',struct.pack('<Q',1))])
        blob=node('device-tree',children=[chosen])
        self.assertEqual(self.bind(blob),(False,False,blob))

    def test_missing_placeholder_rejected(self):
        blob=node('device-tree',children=[node('chosen',[('dram-base',bytes(8)),('darwinboot-owned-dram',struct.pack('<Q',1))])])
        self.assertEqual(self.bind(blob),(False,False,blob))

    def test_marker_outside_chosen_rejected(self):
        blob=node('device-tree',[('dram-base',bytes(8)),('dram-size',bytes(8)),('darwinboot-owned-dram',struct.pack('<Q',1))])
        self.assertEqual(self.bind(blob),(False,False,blob))

    def test_duplicate_chosen_optin_rejected_before_writes(self):
        chosen=node('chosen',[('dram-base',bytes(8)),('dram-size',bytes(8)),('darwinboot-owned-dram',struct.pack('<Q',1))])
        blob=node('device-tree',children=[chosen,chosen])
        self.assertEqual(self.bind(blob),(False,False,blob))

    def test_truncated_or_trailing_data_rejected_without_writes(self):
        blob=add_owned_dram(self.original)
        for bad in (blob[:7],blob[:-1],blob+b'x'):
            self.assertEqual(self.bind(bad),(False,False,bad))

    def test_invalid_allocation_rejected(self):
        blob=add_owned_dram(self.original)
        for base,size in ((0,0x20000000),(0x88ba04000,0),(0xfffffffffffffff0,0x20000000)):
            self.assertEqual(self.bind(blob,base,size),(False,False,blob))

if __name__=='__main__':unittest.main()
