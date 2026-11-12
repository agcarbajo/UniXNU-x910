import pefile
from test_v17_storage_clock import StorageClockTests,ROOT
from patch_v19_reusable_slot import corrected

class ReusableSlotTests(StorageClockTests):
    IMAGE='UFSDxe-v19.efi'

    def test_invalid_slot_does_not_pin_its_unused_context_bank(self):
        for smr in [0x60,0,0x1234]:
            result=self.run_gate([(0x15000800,smr),(0x15000c00,9)])
            self.assertEqual(result['end'],0x11a24)
            self.assertEqual(result['writes'],[(0x604058,4)])
            self.assertEqual(result['logs'],[])

    def test_foreign_stream_reuse_is_preserved_with_native_concurrency(self):
        for smr in [0x80000100,0x80010002]:
            result=self.run_gate([(0x15000800,smr),(0x15000c00,9),(0x604058,2),(0x604078,1)])
            self.assertEqual(result['end'],0x11a24)
            self.assertEqual(result['writes'],[(0x604058,4)])

    def test_matching_foreign_or_broad_mapping_is_not_retired(self):
        for smr,s2cr in [(0x80000060,9),(0x80010061,9),(0x80010061,0)]:
            result=self.run_gate([(0x15000800,smr),(0x15000c00,s2cr)])
            self.assertEqual(result['end'],0x119f8);self.assertEqual(result['writes'],[])

    def test_log_callback_cannot_start_queue_or_reassign_slot_before_write(self):
        for changed in [[(0x604058,2)],[(0x604078,1)],[(0x15000800,0x80000100),(0x15000c00,9)]]:
            result=self.run_gate(after_log=changed)
            self.assertEqual(result['end'],0x119f8);self.assertEqual(result['writes'],[])

    def test_payload_reproducible_and_v14_block_replaced(self):
        before=(ROOT/'artifacts/build/UFSDxe-v17.efi').read_bytes()
        after=(ROOT/'artifacts/build/UFSDxe-v19.efi').read_bytes()
        self.assertEqual(after,corrected(before,(ROOT/'artifacts/build/UfsSmmuReusableSlot.bin').read_bytes()))
        pe=pefile.PE(data=after);self.assertTrue(pe.verify_checksum())
        checksum=pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
        allowed=set(range(0x2c000,0x2d000))|set(range(checksum,checksum+4))
        self.assertTrue({i for i,(x,y) in enumerate(zip(before,after)) if x!=y}<=allowed)
