"""Execute the pinned AArch64 post-link paths with mocked callee returns.

Requires pefile, capstone and unicorn. No device access. These tests establish
control flow and byte scope only; they cannot establish UFS hardware behavior.
"""
from pathlib import Path
import sys
import unittest

import capstone
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from patch_ufs_post_link import corrected, OFFSET

VENDOR = ROOT.parent/'Windows ARM/sources/Mu-Silicium/Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'


def execute(data, exit_status=0, continuation_status=0):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0, 0x30000)
    uc.mem_write(0, pefile.PE(data=data).get_memory_mapped_image())
    uc.mem_map(0x800000, 0x10000)
    uc.reg_write(UC_ARM64_REG_SP, 0x808000)
    calls, trace = [], []

    def hook(machine, address, size, _):
        trace.append(address)
        if address in (0x12324, 0x12398):
            machine.emu_stop()
        if address in (0x1111c, 0x11e4c, 0xf75c):
            calls.append(address)
            if address != 0xf75c:
                machine.reg_write(UC_ARM64_REG_X0, (exit_status if address == 0x1111c else continuation_status) & ((1 << 64)-1))
            machine.reg_write(UC_ARM64_REG_PC, machine.reg_read(UC_ARM64_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.emu_start(0x1230c, 0x30000, count=120)
    return calls, trace


class PostLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = VENDOR.read_bytes()
        cls.new = corrected(cls.old)

    def test_only_original_call_replaced(self):
        self.assertEqual(self.old[:OFFSET], self.new[:OFFSET])
        self.assertEqual(self.old[OFFSET+4:], self.new[OFFSET+4:])
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        instruction = next(md.disasm(self.new[OFFSET:OFFSET+4], OFFSET))
        self.assertEqual((instruction.mnemonic, instruction.op_str), ('bl', '#0x11e4c'))

    def test_old_error_path_reproduces_loop(self):
        calls, trace = execute(self.old, exit_status=-5)
        self.assertEqual(calls, [0x1111c, 0xf75c])
        self.assertGreater(trace.count(0x25020), 10)
        self.assertNotIn(0x12398, trace)

    def test_new_calls_original_continuation(self):
        calls, trace = execute(self.new)
        self.assertEqual(calls, [0x11e4c])
        self.assertEqual(trace[-1], 0x12324)

    def test_new_propagates_continuation_error(self):
        calls, trace = execute(self.new, continuation_status=-5)
        self.assertEqual(calls, [0x11e4c, 0xf75c])
        self.assertEqual(trace[-1], 0x12398)

    def test_unknown_binary_rejected(self):
        with self.assertRaises(ValueError):
            corrected(self.old[:-1]+bytes([self.old[-1] ^ 1]))


if __name__ == '__main__':
    unittest.main()
