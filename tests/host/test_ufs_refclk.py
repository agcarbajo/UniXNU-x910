"""Execute v5 gate writes with simulated MMIO, then the complete resume path."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from patch_ufs_refclk import corrected, START, CALLSITE
from test_ufs_link_resume import simulate


def run(**kwargs):
    kwargs.setdefault('ref_cfg', 0x10000001)
    return simulate(image='UFSDxe-v5.efi', **kwargs)


class RefClockTests(unittest.TestCase):
    def test_sets_only_reference_bit_preserves_other_bits(self):
        status, calls, logs = run()
        self.assertEqual(status, 0)
        self.assertEqual(calls['device_writes'], [(0x5040dc,4,0x14000001)])
        self.assertEqual(calls['ref_wait'], 1)
        self.assertIn('HW=50010000 CFG1=10000001 -> 14000001', logs[0])

    def test_already_enabled_no_write_no_delay(self):
        status, calls, _ = run(ref_cfg=0x14000001)
        self.assertEqual(status, 0)
        self.assertEqual(calls['device_writes'], [])
        self.assertEqual(calls['ref_wait'], 0)

    def test_hw4_supported(self):
        status, calls, _ = run(hw=0x40010000)
        self.assertEqual(status, 0)
        self.assertEqual(len(calls['device_writes']), 1)

    def test_unknown_hardware_no_write_no_uic(self):
        for hw in [0,0x30010000,0x60010000,0xffffffff]:
            status, calls, logs = run(hw=hw)
            self.assertEqual(status, 0xfffffffb)
            self.assertEqual(calls['device_writes'], [])
            self.assertEqual(calls['probe']+calls['wake']+calls['peer'], 0)
            self.assertIn('unsupported HW=', logs[0])

    def test_failed_readback_no_resume(self):
        status, calls, _ = run(reject_ref_write=True)
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['probe']+calls['wake']+calls['peer'], 0)

    def test_gate_precedes_hibern8_and_peer_success(self):
        status, calls, logs = run(states=(1,5))
        self.assertEqual(status, 0)
        self.assertEqual((calls['wake'],calls['peer']), (1,1))
        self.assertIn('TX_FSM=1', logs[2])

    def test_persistent_v4_failure_stays_failure(self):
        status, calls, _ = run(states=(1,5),wake_error=-5,peers=(-5,))
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['peer'], 3)

    def test_still_hibern8_stays_failure(self):
        status, calls, _ = run(states=(1,1))
        self.assertEqual(status, 0xfffffffb)
        self.assertEqual(calls['peer'], 0)

    def test_exact_patch_scope(self):
        original = (ROOT/'artifacts/build/UFSDxe-v4.efi').read_bytes()
        wrapper = (ROOT/'artifacts/build/UfsRefClockResume.bin').read_bytes()
        actual = (ROOT/'artifacts/build/UFSDxe-v5.efi').read_bytes()
        self.assertEqual(actual, corrected(original,wrapper))
        restored = bytearray(actual)
        restored[CALLSITE:CALLSITE+4] = original[CALLSITE:CALLSITE+4]
        restored[START:START+len(wrapper)] = bytes(len(wrapper))
        self.assertEqual(bytes(restored), original)


if __name__ == '__main__': unittest.main()
