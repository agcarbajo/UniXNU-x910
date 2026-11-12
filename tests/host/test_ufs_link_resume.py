"""Run the actual ARM64 resume wrapper with simulated UIC/capability calls."""
from pathlib import Path
import sys
import unittest
import pefile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm64_const as r

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from patch_ufs_link_resume import corrected, START, CALLSITE


def simulate(states=(2,), probe_error=0, wake_error=0, peers=(0,), result=0xa, completed=True,
             image='UFSDxe-v4.efi', ref_cfg=None, hw=0x50010000, reject_ref_write=False):
    data = (ROOT/'artifacts/build'/image).read_bytes()
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0, 0x30000)
    uc.mem_write(0, pefile.PE(data=data).get_memory_mapped_image())
    uc.mem_map(0x400000, 0x10000)
    uc.mem_map(0x500000, 0x10000)
    uc.mem_map(0x800000, 0x10000)
    uc.mem_write(0x400008, (0x500000).to_bytes(8, 'little'))
    device_writes = []
    if ref_cfg is not None:
        uc.mem_map(0x100000, 0x100000)
        uc.mem_write(0x5040dc, ref_cfg.to_bytes(4, 'little'))
        uc.mem_write(0x5040e4, hw.to_bytes(4, 'little'))
        def track_write(machine, access, address, size, value, user):
            device_writes.append((address, size, value))
        uc.hook_add(UC_HOOK_MEM_WRITE, track_write, begin=0x500000, end=0x50ffff)
        if reject_ref_write:
            def reject_readback(machine, access, address, size, value, user):
                machine.mem_write(0x5040dc, ref_cfg.to_bytes(4, 'little'))
            uc.hook_add(UC_HOOK_MEM_READ, reject_readback, begin=0x5040dc, end=0x5040df)
    general = [getattr(r, 'UC_ARM64_REG_X'+str(i)) for i in range(30)]
    for i, reg in enumerate(general): uc.reg_write(reg, i+0xa000)
    uc.reg_write(general[0], 0x400000)
    uc.reg_write(r.UC_ARM64_REG_SP, 0x808000)
    state_list, peer_list = list(states), list(peers)
    counts = {'probe':0, 'wake':0, 'peer':0, 'stall':0}
    if ref_cfg is not None:
        counts.update(ref_wait=0, device_writes=device_writes)
    messages = []
    return_value = []

    def hook(machine, address, size, _):
        if address == CALLSITE+4:
            return_value.append(machine.reg_read(general[0]) & 0xffffffff)
            assert machine.reg_read(r.UC_ARM64_REG_SP) == 0x808000
            assert [machine.reg_read(reg) for reg in general[19:30]] == list(range(0xa013, 0xa01e))
            machine.emu_stop()
            return
        status = 0
        if address == 0x10390:
            counts['probe'] += 1
            if ref_cfg is not None:
                assert int.from_bytes(machine.mem_read(0x5040dc,4),'little') & (1<<26)
                if not (ref_cfg & (1<<26)): assert counts['ref_wait'] == 1
            assert machine.reg_read(general[0]) == 0x400000
            assert [machine.reg_read(reg) for reg in general[1:4]] == [1, 0x410000, 0]
            value = state_list.pop(0) if len(state_list)>1 else state_list[0]
            machine.mem_write(machine.reg_read(general[4]), value.to_bytes(4, 'little'))
            status = probe_error
        elif address == 0x1111c:
            counts['wake'] += 1
            assert machine.reg_read(general[0]) == 0x400000
            assert machine.reg_read(general[1]) == 0
            status = wake_error
        elif address == 0x11e4c:
            counts['peer'] += 1
            assert machine.reg_read(general[0]) == 0x400000
            status = peer_list.pop(0) if len(peer_list)>1 else peer_list[0]
            machine.mem_write(0x504098, result.to_bytes(4, 'little'))
            machine.mem_write(0x504020, (0x400 if completed else 0).to_bytes(4, 'little'))
        elif address == 0x19200:
            delay = machine.reg_read(general[0])
            if delay == 10 and ref_cfg is not None:
                counts['ref_wait'] += 1
            else:
                counts['stall'] += 1
                assert delay == 1000
        elif address == 0x143d4:
            fmt = bytes(machine.mem_read(machine.reg_read(general[2]), 80)).split(b'\0')[0].decode()
            args = tuple(machine.reg_read(general[i]) & 0xffffffff for i in range(3,3+fmt.count('%x')))
            machine.mem_write(machine.reg_read(general[0]), (fmt % args).encode()+b'\0')
        elif address == 0x198e0:
            messages.append(bytes(machine.mem_read(machine.reg_read(general[0]), 128)).split(b'\0')[0].decode())
        else:
            return
        # Exercise the wrapper's ABI preservation across all mocked callees.
        for reg in general[:19]: machine.reg_write(reg, 0xbad)
        machine.reg_write(general[0], status & ((1<<64)-1))
        machine.reg_write(r.UC_ARM64_REG_PC, machine.reg_read(r.UC_ARM64_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.emu_start(CALLSITE, 0x30000, count=1600)
    assert len(return_value) == 1, 'wrapper did not return within instruction bound'
    return return_value[0], counts, messages


class ResumeTests(unittest.TestCase):
    def test_awake_no_exit(self):
        status, calls, logs = simulate()
        self.assertEqual(status, 0)
        self.assertEqual(calls, {'probe':1,'wake':0,'peer':1,'stall':0})
        self.assertIn('TX_FSM=2', logs[0])

    def test_hibern8_exit_verified(self):
        status, calls, _ = simulate(states=(1,2))
        self.assertEqual(status, 0)
        self.assertEqual((calls['probe'],calls['wake']), (2,1))

    def test_missing_wake_completion_requires_awake_and_peer_success(self):
        status, calls, logs = simulate(states=(1,2), wake_error=-5)
        self.assertEqual(status, 0)
        self.assertEqual(calls['peer'], 1)
        self.assertIn('status=fffffffb TX_FSM=2', logs[-1])

    def test_still_hibernating_fails(self):
        status, calls, _ = simulate(states=(1,1))
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['peer'], 0)

    def test_disabled_fails(self):
        status, calls, _ = simulate(states=(0,))
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['wake']+calls['peer'], 0)

    def test_failed_state_read_propagates(self):
        status, calls, _ = simulate(probe_error=-101)
        self.assertEqual(status, (-101)&0xffffffff)
        self.assertEqual(calls['wake']+calls['peer'], 0)

    def test_transient_peer_retry(self):
        status, calls, _ = simulate(peers=(-5,0))
        self.assertEqual(status, 0)
        self.assertEqual((calls['peer'],calls['stall']), (2,1))

    def test_three_attempt_limit(self):
        status, calls, _ = simulate(peers=(-5,))
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual((calls['peer'],calls['stall']), (3,2))

    def test_invalid_attribute_not_retried(self):
        status, calls, _ = simulate(peers=(-5,), result=1)
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['peer'], 1)

    def test_timeout_not_retried(self):
        status, calls, _ = simulate(peers=(-5,), completed=False)
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['peer'], 1)

    def test_change_scope(self):
        original = (ROOT/'artifacts/build/UFSDxe-v3.efi').read_bytes()
        wrapper = (ROOT/'artifacts/build/UfsLinkResume.bin').read_bytes()
        actual = (ROOT/'artifacts/build/UFSDxe-v4.efi').read_bytes()
        self.assertEqual(actual, corrected(original, wrapper))
        restored = bytearray(actual)
        restored[CALLSITE:CALLSITE+4] = original[CALLSITE:CALLSITE+4]
        restored[START:START+len(wrapper)] = bytes(len(wrapper))
        self.assertEqual(bytes(restored), original)


if __name__ == '__main__': unittest.main()
