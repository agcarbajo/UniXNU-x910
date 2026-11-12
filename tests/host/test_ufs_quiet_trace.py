import hashlib
import json
import struct
import pefile
from test_ufs_unique_stream import UniqueStreamTests,ROOT
from quiet_ufs_trace import corrected
from patch_ufs_peer_guard import bl

class QuietTraceTests(UniqueStreamTests):
    IMAGE='UFSDxe-v16.efi'

    def test_success_logs_only_for_initial_retirement(self):
        self.assertEqual(len(self.run_gate()['logs']),2)
        self.assertEqual(self.run_gate([(0x15000800,0x60)])['logs'],[])
        self.assertEqual(len(self.run_gate([(0x604058,1)])['logs']),1)

    def test_payload_reproducible_and_v14_block_replaced(self):
        before=(ROOT/'artifacts/build/UFSDxe-v15.efi').read_bytes()
        after=(ROOT/'artifacts/build/UFSDxe-v16.efi').read_bytes()
        hooks=json.loads((ROOT/'artifacts/build/UfsIoTrace.json').read_text())
        payload=(ROOT/'artifacts/build/UfsSmmuUniqueQuiet.bin').read_bytes()
        self.assertEqual(after,corrected(before,payload,hooks))
        a,b=pefile.PE(data=before),pefile.PE(data=after)
        self.assertTrue(b.verify_checksum())
        allowed=set(range(0x2c000,0x2d000))
        checksum=a.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
        allowed.update(range(checksum,checksum+4))
        for hook in hooks:
            site=hook['site']
            if site==0x11a10:
                self.assertEqual(a.get_data(site,4),b.get_data(site,4))
                continue
            self.assertEqual(b.get_data(site,4),bl(site,hook['target']))
            allowed.update(range(site,site+4))
        self.assertEqual(len(before),len(after))
        self.assertTrue({i for i,(x,y) in enumerate(zip(before,after)) if x!=y}<=allowed)
        directory=a.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        self.assertEqual(a.get_data(directory.VirtualAddress,directory.Size),b.get_data(directory.VirtualAddress,directory.Size))
