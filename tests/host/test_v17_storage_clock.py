import json
import struct
import pefile
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm64_const as r
from test_ufs_unique_stream import UniqueStreamTests,ROOT
from patch_v17_storage_clock import patch_ufs,patch_clock,clock_hooks

class StorageClockTests(UniqueStreamTests):
    IMAGE='UFSDxe-v17.efi'

    def test_unique_stream_allows_native_concurrency_without_smmu_rewrite(self):
        for values in [[(0x604058,2)],[(0x604078,2)],[(0x604058,2),(0x604078,1)]]:
            result=self.run_gate([(0x15000800,0x60),*values])
            self.assertEqual(result['end'],0x11a24)
            self.assertEqual(result['writes'],[(0x604058,4)])
            self.assertEqual(result['logs'],[])

    def test_busy_queues_still_prevent_initial_smmu_handoff(self):
        for addr in [0x604058,0x604078]:
            result=self.run_gate([(addr,2)])
            self.assertEqual(result['end'],0x119f8)
            self.assertEqual(result['writes'],[])
            self.assertTrue(any('stage=' in text for text in result['logs']))

    def test_payload_reproducible_and_v14_block_replaced(self):
        before=(ROOT/'artifacts/build/UFSDxe-v16.efi').read_bytes()
        after=(ROOT/'artifacts/build/UFSDxe-v17.efi').read_bytes()
        self.assertEqual(after,patch_ufs(before,(ROOT/'artifacts/build/UFSDxe-v17.bin').read_bytes()))
        pe=pefile.PE(data=after);self.assertTrue(pe.verify_checksum())
        checksum=pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
        allowed=set(range(0x2c000,0x2d000))|set(range(checksum,checksum+4))
        self.assertTrue({i for i,(x,y) in enumerate(zip(before,after)) if x!=y}<=allowed)

    def test_clock_five_stages_preserve_all_general_registers_flags_and_targets(self):
        before=(ROOT/'artifacts/build/ClockDxe-v10.efi').read_bytes()
        after=(ROOT/'artifacts/build/ClockDxe-v17.efi').read_bytes()
        hooks=json.loads((ROOT/'artifacts/build/ClockRscTrace.json').read_text())
        self.assertEqual(hooks,clock_hooks(before))
        self.assertEqual(after,patch_clock(before,(ROOT/'artifacts/build/ClockDxe-v17.bin').read_bytes(),hooks))
        pe=pefile.PE(data=after);self.assertTrue(pe.verify_checksum())
        for hook in hooks:
            with self.subTest(site=hex(hook['site'])):
                u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(0,0x50000);u.mem_write(0,bytes(pe.get_memory_mapped_image()));u.mem_map(0x800000,0x10000)
                regs=[getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(30)]
                expected=[0x123450000+i for i in range(30)]
                for reg,val in zip(regs,expected):u.reg_write(reg,val)
                u.reg_write(r.UC_ARM64_REG_SP,0x808000);u.reg_write(r.UC_ARM64_REG_NZCV,0xa0000000)
                reached=[];writes=[]
                def code(machine,addr,size,_):
                    if addr==0x9484:
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X2),expected[0])
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X3),expected[1])
                        lr=machine.reg_read(r.UC_ARM64_REG_LR)
                        for reg in regs[:19]:machine.reg_write(reg,0xbad)
                        machine.reg_write(r.UC_ARM64_REG_NZCV,0xf0000000);machine.reg_write(r.UC_ARM64_REG_LR,0xbad);machine.reg_write(r.UC_ARM64_REG_PC,lr)
                    elif addr==int(hook['target'][1:],16):
                        self.assertEqual([machine.reg_read(reg) for reg in regs],expected)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_LR),hook['site']+4)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_SP),0x808000)
                        self.assertEqual(machine.reg_read(r.UC_ARM64_REG_NZCV),0xa0000000)
                        reached.append(addr);machine.emu_stop()
                def write(machine,access,addr,size,value,_):
                    if not 0x800000<=addr<0x810000:writes.append(addr)
                u.hook_add(UC_HOOK_CODE,code);u.hook_add(UC_HOOK_MEM_WRITE,write)
                u.emu_start(hook['site'],0x50000,count=300)
                self.assertEqual(len(reached),1);self.assertEqual(writes,[])
        original=pefile.PE(data=before)
        self.assertEqual(pe.get_data(0x2e468,8),bytes(8))
        directory=original.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(original.get_data(directory.VirtualAddress,directory.Size),pe.get_data(directory.VirtualAddress,directory.Size))
