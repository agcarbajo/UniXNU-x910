"""Emulate UIC diagnostics with real patched instructions and mocked vendor IO."""
from pathlib import Path
import sys
import unittest

import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm64_const as regs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from patch_ufs_post_link import corrected as post_link
from patch_ufs_uic_trace import corrected, START, CALLSITE


class UicTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        vendor = ROOT.parent/'Windows ARM/sources/Mu-Silicium/Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
        cls.v2 = post_link(vendor.read_bytes())
        cls.trace = (ROOT/'artifacts/build/UfsUicTrace.bin').read_bytes()
        cls.v3 = corrected(cls.v2, cls.trace)

    def test_exact_change_scope_and_export(self):
        restored = bytearray(self.v3)
        restored[START:START+len(self.trace)] = bytes(len(self.trace))
        restored[CALLSITE:CALLSITE+4] = self.v2[CALLSITE:CALLSITE+4]
        self.assertEqual(bytes(restored), self.v2)
        self.assertEqual(self.v3, (ROOT/'artifacts/build/UFSDxe-v3.efi').read_bytes())

    def test_registers_error_and_stack_preserved(self):
        machine = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        machine.mem_map(0, 0x30000)
        machine.mem_write(0, pefile.PE(data=self.v3).get_memory_mapped_image())
        machine.mem_map(0x400000, 0x10000)
        machine.mem_map(0x500000, 0x10000)
        machine.mem_map(0x800000, 0x10000)
        machine.mem_write(0x400008, (0x500000).to_bytes(8, 'little'))
        values = {0x4090:3, 0x4094:0x20000, 0x4098:9, 0x409c:0, 0x4030:0x10f, 0x4020:0x400, 0x4034:1}
        for offset, value in values.items():
            machine.mem_write(0x500000+offset, value.to_bytes(4, 'little'))
        general = [getattr(regs, 'UC_ARM64_REG_X'+str(i)) for i in range(30)]
        expected = [0x400000, 0x11] + list(range(2, 30))
        for reg, value in zip(general, expected): machine.reg_write(reg, value)
        machine.reg_write(regs.UC_ARM64_REG_SP, 0x808000)
        formatted, logged, reached = [], [], []

        def hook(uc, address, size, _):
            if address == 0xf75c:
                reached.append(address)
                self.assertEqual([uc.reg_read(r) for r in general], expected)
                self.assertEqual(uc.reg_read(regs.UC_ARM64_REG_SP), 0x808000)
                self.assertEqual(uc.reg_read(regs.UC_ARM64_REG_LR), CALLSITE+4)
                uc.emu_stop()
            if address in (0x143d4, 0x198e0):
                if address == 0x143d4:
                    fmt = bytes(uc.mem_read(uc.reg_read(general[2]), 100)).split(b'\0')[0].decode()
                    args = tuple(uc.reg_read(general[i]) for i in range(3, 3+fmt.count('%x')))
                    formatted.append((fmt, args))
                    uc.mem_write(uc.reg_read(general[0]), (fmt % args).encode()+b'\0')
                else:
                    logged.append(bytes(uc.mem_read(uc.reg_read(general[0]), 256)).split(b'\0')[0].decode())
                for reg in general[:19]: uc.reg_write(reg, 0xbad)
                uc.reg_write(regs.UC_ARM64_REG_PC, uc.reg_read(regs.UC_ARM64_REG_LR))

        machine.hook_add(UC_HOOK_CODE, hook)
        machine.emu_start(CALLSITE, 0x30000, count=300)
        self.assertEqual(reached, [0xf75c])
        self.assertEqual(formatted[0][1], (3, 0x20000, 9, 0))
        self.assertEqual(formatted[1][1], (0x10f, 0x400, 1))
        self.assertEqual(len(logged), 2)

    def test_refuse_unknown_preimage(self):
        with self.assertRaises(ValueError): corrected(bytes(len(self.v2)), self.trace)


if __name__ == '__main__': unittest.main()
