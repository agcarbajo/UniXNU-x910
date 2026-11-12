import binascii
from pathlib import Path
import struct
import sys
import unittest
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from inspect_gpt import audit, Capture

BLOCK = 4096
BLOCKS = 256

def disk():
    image = bytearray(BLOCK * BLOCKS)
    entries = bytearray(128*128)
    entries[:16] = uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4').bytes_le
    entries[16:32] = uuid.UUID(int=123).bytes_le
    struct.pack_into('<QQQ', entries, 32, 16, 128, 0)
    name = 'userdata'.encode('utf-16le'); entries[56:56+len(name)] = name
    for current, alternate, array_lba in [(1, BLOCKS-1, 2), (BLOCKS-1, 1, BLOCKS-5)]:
        h = bytearray(BLOCK); h[:8] = b'EFI PART'
        struct.pack_into('<IIIIQQQQ', h, 8, 0x10000, 92, 0, 0, current, alternate, 6, BLOCKS-6)
        h[56:72] = uuid.UUID(int=456).bytes_le
        struct.pack_into('<QIII', h, 72, array_lba, 128, 128, binascii.crc32(entries))
        struct.pack_into('<I', h, 16, binascii.crc32(h[:92]))
        image[current*BLOCK:(current+1)*BLOCK] = h
        image[array_lba*BLOCK:array_lba*BLOCK+len(entries)] = entries
    return image

def check(image):
    c = Capture(len(image), [(0, image)])
    return audit(c.read, c.total, BLOCK)

class GptTests(unittest.TestCase):
    def test_valid_copies_and_userdata(self):
        r = check(disk()); self.assertTrue(r['consistent'])
        self.assertEqual(r['primary']['partitions'][0]['name'], 'userdata')
    def test_bad_primary_good_backup(self):
        d = disk(); d[BLOCK+56] ^= 1
        r = check(d); self.assertFalse(r['primary']['valid']); self.assertTrue(r['backup']['valid'])
    def test_crc_valid_conflicting_headers(self):
        d = disk(); start = (BLOCKS-1)*BLOCK; d[start+56] ^= 1
        h = bytearray(d[start:start+92]); h[16:20] = bytes(4)
        struct.pack_into('<I', d, start+16, binascii.crc32(h))
        r = check(d); self.assertTrue(r['backup']['valid']); self.assertFalse(r['consistent'])
    def test_oversized_array_is_rejected(self):
        d = disk(); struct.pack_into('<I', d, BLOCK+80, 0xffffffff)
        r = check(d); self.assertIn('excessive', ' '.join(r['primary']['errors']))
    def test_head_tail_only(self):
        d = disk(); c = Capture(len(d), [(0, d[:6*BLOCK]), ((BLOCKS-5)*BLOCK, d[-5*BLOCK:])])
        self.assertTrue(audit(c.read, c.total, BLOCK)['consistent'])
    def test_gdisk_reserved_gap_problem(self):
        d = disk(); struct.pack_into('<Q', d, BLOCK+40, 3)
        r = check(d); self.assertTrue(any('overlaps usable' in e for e in r['primary']['errors']))

if __name__ == '__main__': unittest.main()
