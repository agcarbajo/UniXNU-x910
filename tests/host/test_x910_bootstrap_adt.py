"""Independently decode the generated Apple DT and check the bring-up contract."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from make_x910_bootstrap_adt import generate


def decode(blob):
    offset = 0
    paths = {}
    def walk(parent):
        nonlocal offset
        prop_count, child_count = struct.unpack_from('<II', blob, offset)
        offset += 8
        props = {}
        for _ in range(prop_count):
            raw_name, size = struct.unpack_from('<32sI', blob, offset)
            offset += 36
            key = raw_name.split(b'\0', 1)[0].decode('ascii')
            if key in props or offset+size > len(blob):
                raise ValueError('Invalid ADT property')
            props[key] = blob[offset:offset+size]
            offset += (size+3)&~3
        name = props['name'].rstrip(b'\0').decode('ascii')
        path = '/' if not parent else parent.rstrip('/')+'/'+name
        if path in paths:
            raise ValueError('Duplicate ADT node')
        paths[path] = props
        for _ in range(child_count):
            walk(path)
    walk('')
    if offset != len(blob):
        raise ValueError('Trailing ADT bytes')
    return paths


class X910AdtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'artifacts/kernel-preflight/runtime-20261024T010031Z/kernel-preflight-v2.txt').read_bytes()
        cls.dtb = (ROOT/'artifacts/kernel-preflight/x910-hardware/gts9u-pinned.dtb').read_bytes()

    def test_real_report_tree_has_one_measured_cpu_and_correct_gic(self):
        blob, provenance = generate(self.raw, self.dtb)
        tree = decode(blob)
        cpus = [path for path in tree if path.startswith('/cpus/')]
        self.assertEqual(cpus, ['/cpus/cpu0'])
        self.assertEqual(tree[cpus[0]]['compatible'], b'arm,cortex-a510\0')
        self.assertEqual(struct.unpack('<I', tree[cpus[0]]['timebase-frequency'])[0], 19200000)
        _, bus_base, bus_size = struct.unpack('<QQQ', tree['/arm-io']['ranges'])
        dist, dist_size, redist, redist_size = struct.unpack('<4Q', tree['/arm-io/intc']['reg'])
        self.assertEqual((bus_base+dist, dist_size), (0x17100000, 0x10000))
        self.assertEqual((bus_base+redist, redist_size), (0x17180000, 0x200000))
        self.assertLessEqual(redist+redist_size, bus_size)
        self.assertEqual(provenance['adt_sha256'], hashlib.sha256(blob).hexdigest())
        self.assertFalse(provenance['xnu_hardware_tested'])

    def test_no_fixed_window_storage_gpu_or_apple_root(self):
        tree = decode(generate(self.raw, self.dtb)[0])
        chosen = tree['/chosen']
        self.assertEqual(struct.unpack('<Q', chosen['darwinboot-memory-size'])[0], 512*1024*1024)
        for prop in ('dram-base', 'dram-size', 'root-matching'):
            self.assertNotIn(prop, chosen)
        for path in tree:
            self.assertNotIn('ufs', path)
            self.assertNotIn('gpu', path)
        self.assertEqual(tree['/chosen/memory-map'], {'name': b'memory-map\0'})

    def test_nvram_checksums_and_fresh_entropy(self):
        first = decode(generate(self.raw, self.dtb)[0])['/chosen']
        second = decode(generate(self.raw, self.dtb)[0])['/chosen']
        self.assertEqual(len(first['random-seed']), 64)
        self.assertNotEqual(first['random-seed'], second['random-seed'])
        bank = first['nvram-proxy-data']
        self.assertEqual(len(bank), 8192)
        self.assertEqual(struct.unpack_from('<I', bank, 16)[0], zlib.adler32(bank[20:]))
        for pos in (0, 32, 2096):
            raw = bank[pos:pos+16]
            checksum = sum(raw[:1]+raw[2:])
            while checksum > 255:
                checksum = (checksum&255)+(checksum>>8)
            self.assertEqual(raw[1], checksum)

    def test_unreviewed_dtb_and_failed_allocation_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Samsung DTB'):
            generate(self.raw, b'not a device tree')
        bad = self.raw.replace(b'window_allocate_status=0x0', b'window_allocate_status=0x8000000000000009')
        self.assertNotEqual(bad, self.raw)
        with self.assertRaisesRegex(ValueError, 'window_allocate_status'):
            generate(bad, self.dtb)


if __name__ == '__main__':
    unittest.main()
