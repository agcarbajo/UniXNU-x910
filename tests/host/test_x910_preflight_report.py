import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from x910_preflight_report import validate


def fixture():
    return dict(format_version=1, current_el=1, cntfrq_hz=19200000,
                midr_el1=0x410fd461, mpidr_el1=0x80000000,
                requested_window_bytes=0x20000000, window_base=0x90000000,
                gop_status=0, memory_map_status=0, window_allocate_status=0, window_free_status=0,
                memory_map_stride=48, memory_map_count=2,
                memory_0_type=7, memory_0_base=0x90000000, memory_0_pages=0x10000, memory_0_attributes=8,
                memory_1_type=7, memory_1_base=0xa0000000, memory_1_pages=0x10000, memory_1_attributes=8,
                gop_width=2960, gop_height=1848, gop_pixels_per_scanline=2960,
                gop_framebuffer_base=0xb8000000, gop_framebuffer_bytes=2960*1848*4, gop_pixel_format=1)


def encode(fields):
    return ''.join(f'{name}={value:#x}\n' for name, value in fields.items())


class PreflightReportTests(unittest.TestCase):
    def test_adjacent_free_descriptors_cover_window(self):
        result = validate(encode(fixture()))
        self.assertEqual(result['cpu_part'], '0xd46')
        self.assertEqual(result['tested_window']['bytes'], 512*1024*1024)
        self.assertFalse(result['xnu_entered'])

    def test_hole_is_not_ram(self):
        fields = fixture()
        fields['memory_1_base'] += 4096
        with self.assertRaisesRegex(ValueError, 'hole'):
            validate(encode(fields))

    def test_reserved_memory_cannot_complete_window(self):
        fields = fixture()
        fields['memory_1_type'] = 0
        with self.assertRaisesRegex(ValueError, 'non-conventional'):
            validate(encode(fields))

    def test_failed_free_rejected(self):
        fields = fixture()
        fields['window_free_status'] = 0x8000000000000007
        with self.assertRaisesRegex(ValueError, 'window_free_status'):
            validate(encode(fields))

    def test_duplicate_and_missing_fields_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            validate(encode(fixture())+'current_el=0x1\n')
        fields = fixture()
        del fields['memory_1_pages']
        with self.assertRaisesRegex(ValueError, 'Missing'):
            validate(encode(fields))


if __name__ == '__main__':
    unittest.main()
