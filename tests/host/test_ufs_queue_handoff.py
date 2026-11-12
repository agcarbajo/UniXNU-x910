from pathlib import Path
import struct
import sys
import unittest
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm64_const as r

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from patch_ufs_queue_handoff import corrected, START, HOOKS


class QueueHandoffTests(unittest.TestCase):
    def simulate(self,db=0,tmdb=0,runs=(1,0),bases=(0x123450000,0x123451000),
                 reject_stop=False,race=False,reject_base=False,hook=None,result=0):
        pe=pefile.PE(str(ROOT/'artifacts/build/UFSDxe-v12.efi'))
        uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        uc.mem_map(0,0x50000);uc.mem_write(0,pe.get_memory_mapped_image())
        uc.mem_map(0x400000,0x1000);uc.mem_map(0x500000,0x5000);uc.mem_map(0x800000,0x10000)
        uc.mem_write(0x400008,struct.pack('<QQQ',0x500000,*bases))
        for offset,value in [(0x4058,db),(0x4078,tmdb),(0x4060,runs[0]),(0x4080,runs[1])]:
            uc.mem_write(0x500000+offset,struct.pack('<I',value))
        regs=[getattr(r,'UC_ARM64_REG_X'+str(i)) for i in range(30)]
        expected=[0x300000+i for i in range(30)];expected[19]=0x400000
        for reg,value in zip(regs,expected):uc.reg_write(reg,value)
        uc.reg_write(r.UC_ARM64_REG_LR,0x45000);uc.reg_write(r.UC_ARM64_REG_SP,0x808000)
        uc.reg_write(r.UC_ARM64_REG_NZCV,0xa0000000)
        if hook is not None:
            uc.reg_write(r.UC_ARM64_REG_X0,0x400000)
            expected[0]=0x400000
        calls={'writes':[],'logs':[],'stalls':0,'target':[],'destination':None}

        def returned(machine,value=0):
            lr=machine.reg_read(r.UC_ARM64_REG_LR)
            for reg in regs[:19]:machine.reg_write(reg,0xbad)
            machine.reg_write(r.UC_ARM64_REG_NZCV,0xf0000000)
            machine.reg_write(r.UC_ARM64_REG_X0,value & 0xffffffff)
            machine.reg_write(r.UC_ARM64_REG_LR,0xbad);machine.reg_write(r.UC_ARM64_REG_PC,lr)

        def code(machine,address,size,_):
            if address in (0x1236c,0x12398,0x45000) or (hook and address==hook+4):
                calls['destination']=address;machine.emu_stop()
            elif address==0x143d4:
                buffer=machine.reg_read(r.UC_ARM64_REG_X0)
                text=bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X2),100)).split(b'\0')[0]
                machine.mem_write(buffer,text+b'\0');returned(machine)
            elif address==0x198e0:
                calls['logs'].append(bytes(machine.mem_read(machine.reg_read(r.UC_ARM64_REG_X0),128)).split(b'\0')[0].decode())
                returned(machine)
            elif address==0x19200:
                self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X0),1)
                calls['stalls']+=1;returned(machine)
            elif hook is not None and address==HOOKS[hook][0]:
                calls['target'].append(address)
                if address==0x10390:
                    self.assertEqual([machine.reg_read(reg) for reg in regs],expected)
                    self.assertEqual(machine.reg_read(r.UC_ARM64_REG_LR),hook+4)
                    self.assertEqual(machine.reg_read(r.UC_ARM64_REG_NZCV),0xa0000000)
                    calls['destination']=address;machine.emu_stop()
                else:
                    self.assertEqual(machine.reg_read(r.UC_ARM64_REG_X0),0x400000)
                    returned(machine,result)

        def write(machine,access,address,size,value,_):
            if 0x500000<=address<0x505000:
                calls['writes'].append((address-0x500000,value))
                self.assertIn(address-0x500000,(0x4060,0x4080,0x4050,0x4054,0x4070,0x4074))
                if address-0x500000 in (0x4050,0x4054,0x4070,0x4074):
                    self.assertEqual(struct.unpack('<I',machine.mem_read(0x504060,4))[0]&1,0)
                    self.assertEqual(struct.unpack('<I',machine.mem_read(0x504080,4))[0]&1,0)
                if race and address==0x504060:machine.mem_write(0x504058,struct.pack('<I',1))

        def read(machine,access,address,size,value,_):
            if reject_stop and address==0x504060:machine.mem_write(address,struct.pack('<I',1))
            if reject_base and address==0x504054:machine.mem_write(address,struct.pack('<I',0xff))

        uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_MEM_READ,read)
        uc.emu_start(0x12324 if hook is None else hook,0x50000,count=1000000)
        self.assertIsNotNone(calls['destination'])
        self.assertEqual(uc.reg_read(r.UC_ARM64_REG_SP),0x808000)
        actual=[uc.reg_read(reg) for reg in regs]
        changed={20,21} if calls['destination']==0x1236c else {25} if calls['destination']==0x12398 else set()
        for i in range(19,30):
            if i not in changed:self.assertEqual(actual[i],expected[i],f'x{i}')
        return actual,calls

    def test_idle_running_queues_stop_before_64bit_base_install(self):
        registers,calls=self.simulate(runs=(1,1))
        self.assertEqual(calls['destination'],0x1236c)
        self.assertEqual(registers[20:22],[0xfffe7961,0x4030])
        self.assertEqual(calls['writes'],[(0x4060,0),(0x4080,0),(0x4050,0x23450000),(0x4054,1),(0x4070,0x23451000),(0x4074,1)])
        self.assertEqual(calls['stalls'],0)

    def test_already_stopped_no_runstop_write(self):
        _,calls=self.simulate(runs=(0,0))
        self.assertEqual([x[0] for x in calls['writes']],[0x4050,0x4054,0x4070,0x4074])

    def test_busy_or_invalid_descriptors_do_not_modify_controller(self):
        for args in [dict(db=1),dict(tmdb=2),dict(bases=(0,0x1000)),dict(bases=(0x1001,0x2000))]:
            with self.subTest(args=args):
                registers,calls=self.simulate(**args)
                self.assertEqual((registers[25],calls['destination']),(0xfffffffb,0x12398))
                self.assertEqual(calls['writes'],[])

    def test_stop_timeout_and_race_never_install_new_bases(self):
        for args in [dict(reject_stop=True),dict(race=True)]:
            with self.subTest(args=args):
                registers,calls=self.simulate(**args)
                self.assertEqual((registers[25],calls['destination']),(0xfffffffb,0x12398))
                self.assertTrue(all(offset in (0x4060,0x4080) for offset,_ in calls['writes']))
                if args.get('reject_stop'):self.assertEqual(calls['stalls'],9999)

    def test_base_readback_mismatch_propagates_failure(self):
        registers,calls=self.simulate(reject_base=True)
        self.assertEqual((registers[25],calls['destination']),(0xfffffffb,0x12398))
        self.assertTrue(any('refused' in s for s in calls['logs']))

    def test_stage_status_and_uic_original_arguments_preserved(self):
        for hook,(target,_) in HOOKS.items():
            for result in ([0,-5] if target!=0x10390 else [0]):
                with self.subTest(hook=hex(hook),result=result):
                    registers,calls=self.simulate(hook=hook,result=result)
                    self.assertEqual(calls['target'],[target])
                    self.assertEqual(calls['writes'],[])
                    if target!=0x10390:self.assertEqual(registers[0],result & 0xffffffff)

    def test_pe_and_original_restart_are_preserved(self):
        original=(ROOT/'artifacts/build/UFSDxe-v11.efi').read_bytes()
        payload=(ROOT/'artifacts/build/UfsQueueHandoff.bin').read_bytes()
        result=(ROOT/'artifacts/build/UFSDxe-v12.efi').read_bytes()
        self.assertEqual(result,corrected(original,payload))
        before,after=pefile.PE(data=original),pefile.PE(data=result)
        self.assertTrue(after.verify_checksum())
        self.assertEqual(after.get_data(0x12478,20),before.get_data(0x12478,20))
        directory=before.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(before.get_data(directory.VirtualAddress,directory.Size),after.get_data(directory.VirtualAddress,directory.Size))
        self.assertEqual(after.OPTIONAL_HEADER.SizeOfImage,0x28000)
        with self.assertRaises(ValueError):corrected(bytes(len(original)),payload)


if __name__=='__main__':unittest.main()
