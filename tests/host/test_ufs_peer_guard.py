from pathlib import Path
import struct
import sys
import unittest
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm64_const as r

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from patch_ufs_peer_guard import corrected, START


class PeerGuardTests(unittest.TestCase):
    def simulate(self,db=0,tmdb=0,clear_after=None,peer_result=None):
        pe=pefile.PE(str(ROOT/'artifacts/build/UFSDxe-v11.efi'))
        uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        uc.mem_map(0,0x50000);uc.mem_write(0,pe.get_memory_mapped_image())
        uc.mem_map(0x400000,0x1000);uc.mem_map(0x500000,0x5000)
        uc.mem_map(0x800000,0x10000)
        uc.mem_write(0x400008,struct.pack('<Q',0x500000))
        for offset,value in [(0x4058,db),(0x4078,tmdb),(0x4060,1),(0x4080,1),(0x4030,0x10f),(0x4034,1)]:
            uc.mem_write(0x500000+offset,struct.pack('<I',value))
        regs=[getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(30)]
        values=[0x300000+i for i in range(30)]
        values[20]=0x400000
        for reg,value in zip(regs,values):uc.reg_write(reg,value)
        uc.reg_write(r.UC_ARM64_REG_X0,0x400000)
        uc.reg_write(r.UC_ARM64_REG_LR,0x45000)
        uc.reg_write(r.UC_ARM64_REG_SP,0x808000)
        calls={'stall':0,'peer':0,'writes':[],'logs':[],'destination':None}

        def returned(machine,value=0):
            lr=machine.reg_read(r.UC_ARM64_REG_LR)
            for reg in regs[:19]:machine.reg_write(reg,0xbad)
            machine.reg_write(r.UC_ARM64_REG_X0,value & 0xffffffff)
            machine.reg_write(r.UC_ARM64_REG_LR,0xbad)
            machine.reg_write(r.UC_ARM64_REG_PC,lr)

        def code(machine,address,size,_):
            if address in (0x10430,0x104f0,0x45000):
                calls['destination']=address;machine.emu_stop()
            elif address==0x143d4:
                buffer=machine.reg_read(r.UC_ARM64_REG_X0)
                text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X2),96)).split(b'\0')[0]
                machine.mem_write(buffer,text+b'\0');returned(machine)
            elif address==0x198e0:
                text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X0),128)).split(b'\0')[0]
                calls['logs'].append(text.decode());returned(machine)
            elif address==0x19200:
                self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X0),1)
                calls['stall']+=1
                if calls['stall']==clear_after:
                    machine.mem_write(0x504058,bytes(4));machine.mem_write(0x504078,bytes(4))
                returned(machine)
            elif address==0x11e4c:
                self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X0),0x400000)
                calls['peer']+=1;returned(machine,peer_result)

        def write(machine,access,address,size,value,_):
            if 0x500000<=address<0x505000:calls['writes'].append((address,value))

        uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
        uc.emu_start(0x10408 if peer_result is None else START+0x300,0x50000,count=4000000)
        self.assertIsNotNone(calls['destination'],'bounded path must return')
        self.assertEqual([uc.reg_read(reg) for reg in regs[19:]],values[19:])
        self.assertEqual(uc.reg_read(r.UC_ARM64_REG_SP),0x808000)
        self.assertEqual(calls['writes'],[])
        return uc.reg_read(r.UC_ARM64_REG_X0),calls

    def test_idle_queues_continue_original_uic_without_delay(self):
        status,calls=self.simulate()
        self.assertEqual((status,calls['destination'],calls['stall']),(0,0x10430,0))

    def test_each_pending_queue_is_waited_for(self):
        for db,tmdb in [(1,0),(0,0x80),(3,5)]:
            with self.subTest(db=db,tmdb=tmdb):
                status,calls=self.simulate(db,tmdb,clear_after=3)
                self.assertEqual((status,calls['destination'],calls['stall']),(0,0x10430,3))

    def test_busy_queue_times_out_without_force_clear_or_uic_issue(self):
        status,calls=self.simulate(0x40,0x80)
        self.assertEqual((status,calls['destination']),(0xfffffffb,0x104f0))
        self.assertEqual(calls['stall'],99999)
        self.assertTrue(any('peer busy:' in s for s in calls['logs']))

    def test_peer_trace_preserves_original_success_and_failure(self):
        for result in [0,-5]:
            with self.subTest(result=result):
                status,calls=self.simulate(peer_result=result)
                self.assertEqual(status,result & 0xffffffff)
                self.assertEqual((calls['peer'],calls['destination']),(1,0x45000))
                self.assertEqual(len(calls['logs']),2)

    def test_exact_pe_patch_and_relocations(self):
        original=(ROOT/'artifacts/build/UFSDxe-v5.efi').read_bytes()
        payload=(ROOT/'artifacts/build/UfsPeerQueueGuard.bin').read_bytes()
        result=(ROOT/'artifacts/build/UFSDxe-v11.efi').read_bytes()
        self.assertEqual(result,corrected(original,payload))
        before,after=pefile.PE(data=original),pefile.PE(data=result)
        self.assertTrue(after.verify_checksum())
        directory=before.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(before.get_data(directory.VirtualAddress,directory.Size),after.get_data(directory.VirtualAddress,directory.Size))
        self.assertEqual(after.sections[-1].Characteristics,before.sections[-1].Characteristics)
        self.assertEqual(after.OPTIONAL_HEADER.SizeOfImage,0x27000)
        with self.assertRaises(ValueError):corrected(bytes(len(original)),payload)


if __name__=='__main__':unittest.main()
