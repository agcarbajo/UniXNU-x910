from pathlib import Path
import json
import sys
import unittest
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm64_const as r

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from trace_ufs_io import corrected, describe, START, SECTION_BYTES


class UfsIoTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=(ROOT/'artifacts/build/UFSDxe-v12.efi').read_bytes()
        cls.after=(ROOT/'artifacts/build/UFSDxe-v13.efi').read_bytes()
        cls.hooks=json.loads((ROOT/'artifacts/build/UfsIoTrace.json').read_text())
        cls.payload=(ROOT/'artifacts/build/UfsIoTrace.bin').read_bytes()

    def test_every_call_preserves_registers_flags_stack_and_original_target(self):
        pe=pefile.PE(data=self.after)
        for hook in self.hooks:
            with self.subTest(site=hex(hook['site'])):
                uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
                uc.mem_map(0,0x50000);uc.mem_write(0,pe.get_memory_mapped_image())
                uc.mem_map(0x800000,0x10000)
                regs=[getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(30)]
                expected=[0x123450000+i for i in range(30)]
                for reg,value in zip(regs,expected):uc.reg_write(reg,value)
                uc.reg_write(r.UC_ARM64_REG_SP,0x808000)
                uc.reg_write(r.UC_ARM64_REG_NZCV,0xa0000000)
                uc.mem_write(0x808000,bytes(range(64)))
                events=[];outside_stack=[]

                def returned(machine):
                    lr=machine.reg_read(r.UC_ARM64_REG_LR)
                    for reg in regs[:19]:machine.reg_write(reg,0xbad)
                    machine.reg_write(r.UC_ARM64_REG_LR,0xbad)
                    machine.reg_write(r.UC_ARM64_REG_NZCV,0xf0000000)
                    machine.reg_write(r.UC_ARM64_REG_PC,lr)

                def code(machine,address,size,_):
                    if address==0x143d4:
                        text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X2),100)).split(b'\0')[0]
                        self.assertIn(f'X910 IO > {hook["site"]:04x}'.encode(),text)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X3),expected[0])
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X4),expected[1])
                        machine.mem_write(machine.reg_read(r.UC_ARM64_REG_X0),text+b'\0')
                        events.append('format');returned(machine)
                    elif address==0x198e0:
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X1),0)
                        text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X0),128)).split(b'\0')[0]
                        self.assertIn(b'X910 IO >',text)
                        events.append('log');returned(machine)
                    elif address==hook['target']:
                        self.assertEqual([machine.reg_read(reg) for reg in regs],expected)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_LR),hook['site']+4)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_SP),0x808000)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_NZCV),0xa0000000)
                        self.assertEqual(bytes(machine.mem_read(0x808000,64)),bytes(range(64)))
                        events.append('original');machine.emu_stop()

                def write(machine,access,address,size,value,_):
                    if not 0x800000<=address<0x810000:outside_stack.append(address)

                uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
                uc.emu_start(hook['site'],0x50000,count=300)
                self.assertEqual(events,['format','log','original'])
                self.assertEqual(outside_stack,[])

    def test_pe_layout_reproducibility_and_prior_patches(self):
        self.assertEqual(self.after,corrected(self.before,self.payload,self.hooks))
        before,after=pefile.PE(data=self.before),pefile.PE(data=self.after)
        self.assertTrue(after.verify_checksum())
        self.assertEqual(after.OPTIONAL_HEADER.SizeOfImage,START+SECTION_BYTES)
        directory=before.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(before.get_data(directory.VirtualAddress,directory.Size),after.get_data(directory.VirtualAddress,directory.Size))
        self.assertEqual(before.get_data(0x25000,0x3000),after.get_data(0x25000,0x3000))
        self.assertEqual(before.get_data(0x12324,0x48),after.get_data(0x12324,0x48))

    def test_unknown_preimage_is_refused(self):
        with self.assertRaises(ValueError):describe(bytes(len(self.before)))


if __name__=='__main__':unittest.main()
