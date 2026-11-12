from pathlib import Path
import struct
import sys
import unittest
import pefile
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm64_const as r

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from patch_ufs_unique_stream import corrected

class UniqueStreamTests(unittest.TestCase):
    IMAGE='UFSDxe-v15.efi'
    def run_gate(self,overrides=(),ignored=False,after_log=()):
        pe=pefile.PE(str(ROOT/'artifacts/build'/self.IMAGE))
        u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        for base,size in [(0,0x50000),(0x400000,0x1000),(0x500000,0x1000),
                          (0x600000,0x10000),(0x800000,0x10000),(0x15000000,0x100000)]:u.mem_map(base,size)
        u.mem_write(0,pe.get_memory_mapped_image())
        u.mem_write(0x400008,struct.pack('<Q',0x600000))
        u.mem_write(0x50008c,struct.pack('<I',4))
        values={0x15000020:0x4c017e69,0x15000024:0x60000046,0x15000000:0x250406,
                0x15000800:0x80000060,0x15000c00:0,0x15000820:0x80000060,0x15000c20:8}
        values.update(dict(overrides))
        for addr,val in values.items():u.mem_write(addr,struct.pack('<I',val))
        regs=[getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(31)]
        expected=[0x123450000+i for i in range(31)];expected[19]=0x400000;expected[20]=0x500000
        for reg,val in zip(regs,expected):u.reg_write(reg,val)
        u.reg_write(r.UC_ARM64_REG_SP,0x808000);u.reg_write(r.UC_ARM64_REG_NZCV,0xa0000000)
        events={'writes':[],'end':None,'logs':[]}
        def returned(machine):
            lr=machine.reg_read(r.UC_ARM64_REG_LR)
            for reg in regs[:19]:machine.reg_write(reg,0xbad)
            machine.reg_write(r.UC_ARM64_REG_NZCV,0xf0000000)
            machine.reg_write(r.UC_ARM64_REG_LR,0xbad);machine.reg_write(r.UC_ARM64_REG_PC,lr)
        def code(machine,addr,size,_):
            if addr==0x143d4:
                text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X2),128)).split(b'\0')[0]
                events['logs'].append(text.decode())
                machine.mem_write(machine.reg_read(r.UC_ARM64_REG_X0),text+b'\0');returned(machine)
            elif addr==0x198e0:
                for target,value in after_log:machine.mem_write(target,struct.pack('<I',value))
                returned(machine)
            elif addr==0x11a14:
                self.assertEqual([machine.reg_read(reg) for reg in regs],expected)
                self.assertEqual(machine.reg_read(r.UC_ARM64_REG_NZCV),0xa0000000)
            elif addr in (0x119f8,0x11a24):
                events['end']=addr;machine.emu_stop()
        def write(machine,access,addr,size,value,_):
            if not 0x800000<=addr<0x810000:
                events['writes'].append((addr,value))
        # Restore the old register immediately after a simulated ignored MMIO write.
        def failed_readback(machine,addr,size,_):
            if ignored and events['writes'] and events['writes'][-1][0]==0x15000800:
                machine.mem_write(0x15000800,struct.pack('<I',0x80000060))
        u.hook_add(UC_HOOK_CODE,failed_readback);u.hook_add(UC_HOOK_CODE,code);u.hook_add(UC_HOOK_MEM_WRITE,write)
        u.emu_start(0x11a10,0x50000,count=10000)
        self.assertEqual(u.reg_read(r.UC_ARM64_REG_SP),0x808000)
        self.assertEqual([u.reg_read(reg) for reg in regs[19:]],expected[19:])
        return events

    def test_reviewed_duplicate_removed_before_original_doorbell(self):
        result=self.run_gate()
        self.assertEqual(result['end'],0x11a24)
        self.assertEqual(result['writes'],[(0x15000800,0x60),(0x604058,4)])

    def test_subsequent_submit_with_unique_entry_does_not_rewrite_smmu(self):
        result=self.run_gate([(0x15000800,0x60)])
        self.assertEqual(result['writes'],[(0x604058,4)])
        self.assertEqual(result['end'],0x11a24)

    def test_changed_layout_or_queues_refuse_all_mmio_writes(self):
        for addr,val in [(0x15000020,0xffffffff),(0x15000024,0x80000046),(0x15000000,0x25040e),
                         (0x604058,1),(0x604078,1),(0x15000820,0x80000061),
                         (0x15000c20,9),(0x15000c00,1),(0x15000800,0x80010060)]:
            with self.subTest(addr=hex(addr)):
                result=self.run_gate([(addr,val)])
                self.assertEqual(result['end'],0x119f8);self.assertEqual(result['writes'],[])

    def test_extra_or_masked_overlap_at_last_entry_is_rejected(self):
        for value in [0x80000060,0x80010061]:
            result=self.run_gate([(0x15000800+104*4,value)])
            self.assertEqual(result['end'],0x119f8);self.assertEqual(result['writes'],[])

    def test_write_ignored_by_firmware_blocks_dma(self):
        result=self.run_gate(ignored=True)
        self.assertEqual(result['end'],0x119f8)
        self.assertEqual(result['writes'],[(0x15000800,0x60)])

    def test_payload_reproducible_and_v14_block_replaced(self):
        before=(ROOT/'artifacts/build/UFSDxe-v13.efi').read_bytes()
        after=(ROOT/'artifacts/build/UFSDxe-v15.efi').read_bytes()
        self.assertEqual(after,corrected(before,(ROOT/'artifacts/build/UfsSmmuUniqueStream.bin').read_bytes()))
        pe=pefile.PE(data=after)
        self.assertTrue(pe.verify_checksum())
        self.assertNotEqual(after,(ROOT/'artifacts/build/UFSDxe-v14.efi').read_bytes())
        for a,b in [(0x25000,0x28000),(0x28000,0x2c000)]:self.assertEqual(before[a:b],after[a:b])

if __name__=='__main__':unittest.main()
