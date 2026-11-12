"""Run every inserted native Clock call stub with integer/stack/flags checks."""
from pathlib import Path
import json
import sys
import unittest
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm64_const as r

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from trace_native_clock import patched, describe, START, SECTION_BYTES


class ClockTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = (ROOT/'sources/mu-gts9wifi-reference/gts9wifi/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi').read_bytes()
        cls.image = (ROOT/'artifacts/build/ClockDxe-v9.efi').read_bytes()
        cls.hooks = json.loads((ROOT/'artifacts/build/ClockTrace.json').read_text())
        cls.payload = (ROOT/'artifacts/build/ClockTrace.bin').read_bytes()

    def test_pe_layout_and_reproducibility(self):
        self.assertEqual(self.image,patched(self.data,self.payload,self.hooks))
        pe = pefile.PE(data=self.image)
        self.assertEqual(pe.FILE_HEADER.NumberOfSections,4)
        self.assertEqual(pe.sections[-1].Name,b'.trace\0\0')
        self.assertEqual(pe.sections[-1].Characteristics,0x60000020)
        self.assertEqual(pe.OPTIONAL_HEADER.SizeOfImage,START+SECTION_BYTES)
        self.assertTrue(pe.verify_checksum())
        before = pefile.PE(data=self.data)
        directory = before.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(before.get_data(directory.VirtualAddress,directory.Size),
                         pe.get_data(directory.VirtualAddress,directory.Size))

    def test_all_calls_keep_original_abi_and_tail_target(self):
        pe = pefile.PE(data=self.image)
        for hook in self.hooks:
            with self.subTest(site=hex(hook['site']),kind=hook['kind']):
                uc = Uc(UC_ARCH_ARM64,UC_MODE_ARM)
                uc.mem_map(0,0x50000)
                uc.mem_write(0,pe.get_memory_mapped_image())
                uc.mem_map(0x800000,0x10000)
                registers = [getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(30)]
                expected = [0x200000+i for i in range(30)]
                if hook['kind']=='blr':
                    expected[int(hook['target'][1:])] = 0x40000
                target = int(hook['target'][1:],0) if hook['kind']=='bl' else 0x40000
                for reg,value in zip(registers,expected): uc.reg_write(reg,value)
                uc.reg_write(r.UC_ARM64_REG_SP,0x808000)
                uc.reg_write(r.UC_ARM64_REG_NZCV,0xa0000000)
                uc.mem_write(0x808000,bytes(range(64)))
                logs,reached = [],[]

                def code(machine,address,size,_):
                    if address == 0x9484:
                        self.assertEqual(machine.reg_read(registers[0]),0x80000000)
                        message = bytes(machine.mem_read(machine.reg_read(registers[1]),100)).split(b'\0')[0].decode()
                        self.assertIn(f'X910 CLK > {hook["site"]:04x}',message)
                        self.assertEqual(machine.reg_read(registers[2]),expected[0])
                        self.assertEqual(machine.reg_read(registers[3]),expected[1])
                        if hook['site'] in (0xc510,0xc578):
                            self.assertIn('name=%a',message)
                        logs.append(message)
                        lr = machine.reg_read(r.UC_ARM64_REG_LR)
                        for reg in registers[:19]: machine.reg_write(reg,0xbad)
                        machine.reg_write(r.UC_ARM64_REG_NZCV,0xf0000000)
                        machine.reg_write(r.UC_ARM64_REG_LR,0xbad)
                        machine.reg_write(r.UC_ARM64_REG_PC,lr)
                    if address == target:
                        self.assertEqual([machine.reg_read(reg) for reg in registers],expected)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_LR),hook['site']+4)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_SP),0x808000)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_NZCV),0xa0000000)
                        self.assertEqual(bytes(machine.mem_read(0x808000,64)),bytes(range(64)))
                        reached.append(address)
                        machine.emu_stop()

                uc.hook_add(UC_HOOK_CODE,code)
                uc.emu_start(hook['site'],0x50000,count=200)
                self.assertEqual(len(logs),1)
                self.assertEqual(reached,[target])

    def test_bad_preimage_is_refused(self):
        with self.assertRaises(ValueError): describe(bytes(len(self.data)))


if __name__ == '__main__': unittest.main()
