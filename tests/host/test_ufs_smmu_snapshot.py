from pathlib import Path
import struct
import sys
import unittest
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm64_const as r

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from patch_ufs_smmu_snapshot import corrected, START, CALLSITE


class SmmuSnapshotTests(unittest.TestCase):
    def simulate(self,id0=0x8000004,id1=0x30000010,cr0=0,entries=((1,0x80000060,1),)):
        pe=pefile.PE(str(ROOT/'artifacts/build/UFSDxe-v14.efi'))
        uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        uc.mem_map(0,0x50000);uc.mem_write(0,pe.get_memory_mapped_image())
        uc.mem_map(0x400000,0x1000);uc.mem_map(0x500000,0x1000);uc.mem_map(0x600000,0x5000)
        uc.mem_map(0x800000,0x10000);uc.mem_map(0x15000000,0x100000)
        uc.mem_write(0x400008,struct.pack('<QQ',0x600000,0x123456000))
        uc.mem_write(0x500018,struct.pack('<Q',0x123456020))
        for offset,value in [(0,cr0),(0x20,id0),(0x24,id1)]:uc.mem_write(0x15000000+offset,struct.pack('<I',value))
        shift=16 if id1&0x80000000 else 12
        pages=2<<((id1>>28)&7)
        for index,smr,s2cr in entries:
            uc.mem_write(0x15000800+index*4,struct.pack('<I',smr))
            uc.mem_write(0x15000c00+index*4,struct.pack('<I',s2cr))
            cb=s2cr&0xff;offset=(pages+cb)<<shift
            if offset+0x70<=0x100000:
                base=0x15000000+offset
                uc.mem_write(0x15000000+(1<<shift)+cb*4,struct.pack('<I',0x100ff))
                for off,val in [(0,3),(0x20,0xa7702000),(0x24,0x12),(0x30,0x80803520),(0x58,2),(0x60,0xbda68000),(0x64,0),(0x68,0x410)]:
                    uc.mem_write(base+off,struct.pack('<I',val))
        regs=[getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(30)]
        expected=[0x300000+i for i in range(30)];expected[19]=0x400000;expected[20]=0x500000
        for reg,value in zip(regs,expected):uc.reg_write(reg,value)
        uc.reg_write(r.UC_ARM64_REG_SP,0x808000)
        calls={'logs':[],'formats':[],'reads':[],'writes':[],'destination':None}

        def returned(machine):
            lr=machine.reg_read(r.UC_ARM64_REG_LR)
            for reg in regs[:19]:machine.reg_write(reg,0xbad)
            machine.reg_write(r.UC_ARM64_REG_LR,0xbad);machine.reg_write(r.UC_ARM64_REG_PC,lr)

        def code(machine,address,size,_):
            if address==0x119f8:
                calls['destination']=address;machine.emu_stop()
            elif address==0x143d4:
                text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X2),128)).split(b'\0')[0]
                calls['formats'].append((text.decode(),[machine.reg_read(regs[i]) for i in range(3,7)]))
                machine.mem_write(machine.reg_read(r.UC_ARM64_REG_X0),text+b'\0');returned(machine)
            elif address==0x198e0:
                text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X0),128)).split(b'\0')[0]
                calls['logs'].append(text.decode());returned(machine)

        def read(machine,access,address,size,value,_):
            if 0x15000000<=address<0x15100000:calls['reads'].append(address)

        def write(machine,access,address,size,value,_):
            if not 0x800000<=address<0x810000:calls['writes'].append((address,value))

        uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_READ,read);uc.hook_add(UC_HOOK_MEM_WRITE,write)
        uc.emu_start(CALLSITE,0x50000,count=50000)
        self.assertEqual(calls['destination'],0x119f8)
        self.assertEqual(uc.reg_read(r.UC_ARM64_REG_X0),0xfffffffb)
        self.assertEqual([uc.reg_read(reg) for reg in regs[19:]],expected[19:])
        self.assertEqual(uc.reg_read(r.UC_ARM64_REG_SP),0x808000)
        self.assertEqual(calls['writes'],[],'snapshot must not change MMIO, tables or descriptors')
        return calls

    def test_translated_stream_registers_are_captured_without_table_walk_or_dma(self):
        calls=self.simulate()
        table=next(args for text,args in calls['formats'] if 'TTBR0=' in text)
        self.assertEqual(table,[0x12,0xa7702000,0x80803520,2])
        self.assertIn(0x15011020,calls['reads'])
        dma=next(args for text,args in calls['formats'] if 'UTRL=' in text)
        self.assertEqual(dma,[1,0x23456000,1,0x23456020])

    def test_64k_register_pages_decode_within_dt_window(self):
        calls=self.simulate(id1=0x80000010)
        self.assertIn(0x15030020,calls['reads'])

    def test_invalid_ids_extended_mode_and_indexed_layout_are_declined(self):
        for args in [dict(id0=0xffffffff),dict(id1=0xffffffff),dict(cr0=8),dict(id0=4),dict(id0=0x8000000)]:
            with self.subTest(args=args):
                calls=self.simulate(**args)
                self.assertTrue(any('unsupported' in text for text in calls['logs']))
                self.assertTrue(all(a<0x15000800 for a in calls['reads']))

    def test_unrelated_streams_ignored_and_masked_ufs_match_decoded(self):
        calls=self.simulate(entries=((0,0x80001003,2),(2,0x801f0060,1)))
        matches=[args[0] for text,args in calls['formats'] if 'SMMU match=' in text]
        self.assertEqual(matches,[2])

    def test_bypass_and_fault_entries_do_not_read_context_banks(self):
        for mode in [1,2]:
            with self.subTest(mode=mode):
                calls=self.simulate(entries=((1,0x80000060,(mode<<16)|1),))
                self.assertFalse(any('CB=' in text for text in calls['logs']))
                self.assertTrue(any('DMA blocked for' in text for text in calls['logs']))

    def test_context_bank_outside_count_or_dt_span_is_not_read(self):
        for args in [dict(id1=0x30000001),dict(id1=0xb0000010)]:
            with self.subTest(args=args):
                calls=self.simulate(**args)
                self.assertTrue(any('outside' in text for text in calls['logs']))
                self.assertFalse(any(a>=0x15001000 for a in calls['reads']))

    def test_scan_is_bounded_without_matching_stream(self):
        calls=self.simulate(id0=0x80000ff,entries=())
        matches=[args[0] for text,args in calls['formats'] if 'mapping review' in text]
        self.assertEqual(matches,[0])
        self.assertLessEqual(len(calls['reads']),3+255)

    def test_pe_layout_relocations_and_scope(self):
        before=(ROOT/'artifacts/build/UFSDxe-v13.efi').read_bytes()
        payload=(ROOT/'artifacts/build/UfsSmmuSnapshot.bin').read_bytes()
        after=(ROOT/'artifacts/build/UFSDxe-v14.efi').read_bytes()
        self.assertEqual(after,corrected(before,payload))
        a,b=pefile.PE(data=before),pefile.PE(data=after)
        self.assertTrue(b.verify_checksum())
        directory=a.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(a.get_data(directory.VirtualAddress,directory.Size),b.get_data(directory.VirtualAddress,directory.Size))
        self.assertEqual(b.OPTIONAL_HEADER.SizeOfImage,START+0x1000)
        checksum=a.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
        allowed=set(range(CALLSITE,CALLSITE+4))|set(range(checksum,checksum+4))
        for obj,field in [(a.OPTIONAL_HEADER,'SizeOfImage'),(a.OPTIONAL_HEADER,'SizeOfCode'),(a.sections[-1],'Misc_VirtualSize'),(a.sections[-1],'SizeOfRawData')]:
            offset=obj.get_field_absolute_offset(field);allowed.update(range(offset,offset+4))
        changes={i for i,(x,y) in enumerate(zip(before,after)) if x!=y}
        self.assertTrue(changes<=allowed)
        with self.assertRaises(ValueError):corrected(bytes(len(before)),payload)


if __name__=='__main__':unittest.main()
