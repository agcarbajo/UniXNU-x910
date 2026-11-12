"""Ensure adding the ESP cannot change existing Samsung/Ubuntu partitions."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import deploy_x910_esp as target


class EspGPTTests(unittest.TestCase):
    def setUp(self):
        plan = json.loads((target.BASE/'plan.json').read_text())
        self.metadata = [{'name': m['name'], 'lba': m['lba'],
                          'data': (target.BASE/(m['name']+'.after.bin')).read_bytes()}
                         for m in plan['metadata']]
        self.guid = 'f172aab8-bc82-4f06-97a2-9c359b917d16'

    def test_existing_entries_and_samsung_layout_unchanged(self):
        before = target.check(self.metadata)['primary']
        changed = target.add_esp(self.metadata, self.guid)
        after = target.check(changed)['primary']
        self.assertEqual(after['partitions'][:-1], before['partitions'])
        self.assertEqual(after['entry_count'], 40)
        self.assertEqual(after['entries_lba'], before['entries_lba'])
        self.assertEqual(after['last_usable'], before['last_usable'])
        esp = after['partitions'][-1]
        self.assertEqual(esp['name'], 'unixnuesp')
        self.assertEqual(esp['type_guid'], target.ESP_TYPE)
        self.assertEqual((esp['first_lba'], esp['last_lba']), (216162304, 216293375))
        self.assertEqual((esp['last_lba']-esp['first_lba']+1)*4096, 512*1024**2)
        for old, new in zip(self.metadata, changed):
            allowed = set(range(4480, 4608)) if old['name'].endswith('array') else set(range(16, 20))|set(range(88, 92))
            self.assertTrue(all(i in allowed for i, (a, b) in enumerate(zip(old['data'], new['data'])) if a != b))

    def test_double_creation_rejected(self):
        with self.assertRaises(ValueError):
            target.add_esp(target.add_esp(self.metadata, self.guid), self.guid)

    def test_corrupt_gpt_rejected(self):
        damaged = [dict(m) for m in self.metadata]
        data = bytearray(damaged[0]['data']); data[16] ^= 1
        damaged[0]['data'] = bytes(data)
        with self.assertRaises(ValueError):
            target.add_esp(damaged, self.guid)

    def test_overlap_rejected(self):
        original = target.START
        try:
            target.START = 102062080
            with self.assertRaises(ValueError):
                target.add_esp(self.metadata, self.guid)
        finally:
            target.START = original


if __name__ == '__main__':
    unittest.main()
