"""Host unit tests of the iPadOS 27 root writer's bounds and manifest logic. No device, no adb, no large inputs.

Run: python3 -m unittest tools/test_write_ipados_root27.py  (or python3 tools/test_write_ipados_root27.py)
"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import write_ipados_root27 as w  # noqa: E402

MIB, GIB = w.MIB, w.GIB
WINDOWS = [('OS', 9613344768, '8a12cdad43f8f0d33dadcf01a800a560222baf40c05f71374c460ba57ba3a739'),
           ('SystemOS', 6016729088, 'd5b4873d35c85f96eaafaa31c59602b485afe33b5067eff1af67ba31204cdb4a')]
OBJECTS = [('OS.vroot', 2347008 * 32, '11' * 32), ('SystemOS.vroot', 1468928 * 32, '22' * 32)]


class Bounds(unittest.TestCase):
    def setUp(self):
        self.entries, self.end = w.layout(WINDOWS, OBJECTS)

    def test_constants(self):
        self.assertEqual(w.PART_BYTES, 136901033984)
        self.assertEqual(w.ROOT17_END, 9382658048)          # iOS 17 root-plan.json image_bytes
        self.assertLessEqual(w.ROOT17_END, w.BASE)
        self.assertLessEqual(w.REGION_LIMIT, w.TAIL17_START)
        self.assertLess((w.SHNGDATA17_LBA - w.FIRST) * w.LBA, w.PART_BYTES)
        self.assertGreaterEqual((w.SHNGDATA17_LBA - w.FIRST) * w.LBA, w.TAIL17_START)
        w.static_checks()

    def test_layout_offsets(self):
        names = [e['name'] for e in self.entries]
        self.assertEqual(names, ['OS', 'SystemOS', 'OS.vroot', 'SystemOS.vroot'])
        self.assertEqual(self.entries[0]['offset'], 16 * GIB + MIB)
        self.assertEqual(self.entries[1]['offset'], 16 * GIB + MIB + 9168 * MIB)
        self.assertEqual(self.entries[2]['offset'], 16 * GIB + MIB + (9168 + 5738) * MIB)
        self.assertEqual(self.entries[3]['offset'], 16 * GIB + MIB + (9168 + 5738 + 72) * MIB)
        self.assertEqual(self.end, 16 * GIB + MIB + (9168 + 5738 + 72 + 45) * MIB)   # 31408 MiB
        for a, b in zip(self.entries, self.entries[1:]):
            self.assertLessEqual(a['offset'] + a['size'], b['offset'])
        for e in self.entries:
            self.assertEqual(e['offset'] % MIB, 0)
            self.assertEqual((e['block_size'], e['flags']), (512, 1) if e['kind'] == 'window' else (4096, 3))

    def test_accepts_region(self):
        self.assertEqual(w.check_write(w.BASE, MIB, self.end), w.FIRST * 4096 + w.BASE)
        last = self.end - MIB
        self.assertEqual(w.check_write(last, MIB, self.end), w.FIRST * 4096 + last)

    def test_rejects_outside(self):
        bad = [
            (0, 4096), (0, MIB), (MIB, 64 * MIB),                       # iOS 17 manifest / OS17
            (w.ROOT17_END - MIB, MIB), (8 * GIB, 64 * MIB),            # inside the 17 root
            (w.BASE - MIB, MIB), (w.BASE - MIB, 2 * MIB),              # just below, or straddling, the base
            (self.end, MIB), (self.end - MIB, 2 * MIB),                # past the region end
            (w.TAIL17_START, MIB), (w.PART_BYTES - MIB, MIB),          # 17 Data/log tail
            (w.PART_BYTES, MIB), (w.BASE + 4096, MIB),                 # beyond partition / unaligned
            (w.BASE, 0), (w.BASE, -MIB), (-MIB, 2 * MIB),
        ]
        for offset, length in bad:
            with self.assertRaises(w.Bounds, msg=(offset, length)):
                w.check_write(offset, length, self.end)
        for region_end in (w.REGION_LIMIT + MIB, w.TAIL17_START, w.PART_BYTES, w.BASE, w.BASE + 4096):
            with self.assertRaises(w.Bounds):
                w.check_write(w.BASE, MIB, region_end)
        with self.assertRaises(w.Bounds):
            w.check_write(float(w.BASE), MIB, self.end)

    def test_every_chunk_inside(self):
        chunks = w.chunk_plan(self.entries, self.end)
        self.assertEqual([c[0] for c in chunks], list(range(len(chunks))))
        self.assertEqual(sum(c[3] for c in chunks), sum(e['size'] for e in self.entries))
        self.assertEqual(len(chunks), 144 + 90 + 2 + 1)
        for _, entry, done, length, absolute in chunks:
            offset = absolute - w.FIRST * 4096
            self.assertGreaterEqual(offset, w.BASE + MIB)            # the manifest MiB is not a data chunk
            self.assertLessEqual(offset + length, self.end)
            self.assertLessEqual(length, w.CHUNK)
            for low, high, _ in w.protected_ranges():
                self.assertFalse(offset < high and low < offset + length)

    def test_layout_rejects_oversize(self):
        with self.assertRaises(w.Bounds):
            w.layout([('OS', 16 * GIB, '00' * 32)], [])
        with self.assertRaises(w.Bounds):
            w.layout(WINDOWS, OBJECTS, base=0)
        with self.assertRaises(w.Bounds):
            w.layout(WINDOWS + [('OS', 512, '00' * 32)], [])         # duplicate name
        with self.assertRaises(w.Bounds):
            w.layout([('OS', 1000, '00' * 32)], [])                  # window not 512-aligned


class Manifest(unittest.TestCase):
    def setUp(self):
        self.entries, self.end = w.layout(WINDOWS, OBJECTS)
        self.block = w.manifest_block(self.entries, self.end)

    def test_round_trip(self):
        version, image_bytes, rows = w.parse_manifest(self.block)
        self.assertEqual((version, image_bytes), (2, self.end))
        self.assertEqual([r[0] for r in rows], ['OS', 'SystemOS', 'OS.vroot', 'SystemOS.vroot'])
        self.assertEqual(self.block[:8], b'SHNGROOT')
        self.assertEqual(struct.unpack_from('<IIQ', self.block, 8), (2, 4, self.end))
        self.assertEqual(hashlib.sha256(self.block[:4064]).digest(), self.block[4064:])
        self.assertEqual(struct.unpack_from('<II', self.block, 24 + 128 * 2 + 48), (4096, 3))
        self.assertEqual(struct.unpack_from('<II', self.block, 24 + 48), (512, 1))
        self.assertEqual(self.block[24 + 128 * 4:4064], bytes(4064 - 24 - 128 * 4))

    def test_rejects_tampering(self):
        block = bytearray(self.block)
        block[100] ^= 1
        with self.assertRaises(ValueError):
            w.parse_manifest(bytes(block))
        # Valid hash, but an entry moved below the 27 base: refused by the X910 base rule.
        block = bytearray(self.block)
        struct.pack_into('<Q', block, 24 + 32, 4096)
        block[4064:] = hashlib.sha256(bytes(block[:4064])).digest()
        with self.assertRaises(ValueError):
            w.parse_manifest(bytes(block))
        # Overlap between two entries.
        block = bytearray(self.block)
        struct.pack_into('<Q', block, 24 + 128 + 32, self.entries[0]['offset'] + MIB)
        block[4064:] = hashlib.sha256(bytes(block[:4064])).digest()
        with self.assertRaises(ValueError):
            w.parse_manifest(bytes(block))


class NoDevice(unittest.TestCase):
    """The refusal paths and --dry-run must never reach adb."""
    def setUp(self):
        self.saved = w.remote, w.sources, sys.argv

        def forbidden():
            raise AssertionError('adb reached')
        w.remote = forbidden
        paths = {name: Path('/nonexistent') for name, _, _ in WINDOWS + OBJECTS}
        w.sources = lambda: (WINDOWS, OBJECTS, paths)
        self.entries, self.end = w.layout(WINDOWS, OBJECTS)

    def tearDown(self):
        w.remote, w.sources, sys.argv = self.saved

    def test_write_chunk_refuses_before_adb(self):
        for offset in (0, w.MIB, w.ROOT17_END - w.MIB, w.BASE - w.MIB, self.end, w.TAIL17_START):
            with self.assertRaises(w.Bounds):
                w.write_chunk(bytes(w.MIB), w.FIRST * 4096 + offset, self.end, Path('/nonexistent'))

    def test_dry_run(self):
        sys.argv = ['write_ipados_root27.py', 'write', '--dry-run']
        w.main()

    def test_protected_checks(self):
        if not (w.ART17/'root-write.log').exists():
            self.skipTest('iOS 17 artifacts not present')
        checks = w.protected_checks()
        labels = [c[0] for c in checks]
        self.assertEqual(labels[0], 'root17-manifest')
        self.assertIn('shngdata17-header', labels)
        self.assertEqual(len(checks), 7)
        for _, offset, length, _ in checks:
            self.assertTrue(offset + length <= w.ROOT17_END or offset >= w.TAIL17_START)


if __name__ == '__main__':
    unittest.main()
