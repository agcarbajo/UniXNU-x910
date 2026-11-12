from pathlib import Path
import struct
import sys
import unittest
import pefile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from preserve_display_clock import patched, LIST, SLOT, EXPECTED


class DisplayTakeoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = (ROOT/'artifacts/build/ClockDxe-v9.efi').read_bytes()
        cls.after = patched(cls.before)

    def test_only_display_list_pointer_relocation_and_checksum_change(self):
        before,after = pefile.PE(data=self.before),pefile.PE(data=self.after)
        self.assertTrue(after.verify_checksum())
        self.assertEqual(after.get_data(LIST,48),struct.pack('<6Q',*EXPECTED[:4],0,0))
        entry = next(e for b in before.DIRECTORY_ENTRY_BASERELOC for e in b.entries if e.rva==SLOT)
        checksum = before.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
        pointer = before.get_offset_from_rva(SLOT)
        reloc = entry.struct.get_file_offset()
        allowed = set(range(pointer,pointer+8)) | set(range(reloc,reloc+2)) | set(range(checksum,checksum+4))
        changes = {i for i,(x,y) in enumerate(zip(self.before,self.after)) if x!=y}
        self.assertTrue(changes)
        self.assertTrue(changes <= allowed)
        self.assertEqual(len(self.before),len(self.after))
        # Keep all executable instructions, including the real Clock methods.
        for section in before.sections:
            if section.Characteristics & 0x20000000:
                self.assertEqual(section.get_data(),after.get_data(section.VirtualAddress,section.SizeOfRawData))

    def test_nonzero_relocation_keeps_list_terminator_null(self):
        for base in (0xbdac6000,0x123450000):
            with self.subTest(base=hex(base)):
                pe = pefile.PE(data=self.after)
                pe.relocate_image(base)
                values = struct.unpack('<6Q',pe.get_data(LIST,48))
                self.assertEqual(values,tuple(base+x for x in EXPECTED[:4])+(0,0))
                self.assertEqual(pe.get_data(0x2e478,8),struct.pack('<Q',base+0x13200))

    def test_unknown_image_rejected(self):
        with self.assertRaises(ValueError): patched(bytes(len(self.before)))


if __name__ == '__main__': unittest.main()
