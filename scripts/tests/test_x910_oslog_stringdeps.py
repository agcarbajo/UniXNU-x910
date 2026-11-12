#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_oslog_stringdeps_export import priority_files
from x910_oslog_uuidtext_offline import verify_metadata, safe_link_metadata


class StringDependenciesTests(unittest.TestCase):
    def test_priority_focuses_on_actual_missing_decoder_uuids(self):
        a="93"+"72A6310DAB30C19F8196B8EDB8F503"
        b="1A"+"DEA8CA9F2635A9A87E72E44C37B897"
        result=priority_files({
            "apple_subsystem_missing_uuid_top":[{"uuid":a},{"uuid":"../../bad"}],
            "missing_uuid_top":[{"uuid":b},{"uuid":a}],
        })
        self.assertEqual(result,[("93",a[2:]),("1A",b[2:])])
        self.assertLessEqual(len(result),18)

    def test_verified_dsc_and_uuid_files_linked_in_archive(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            files=[]
            rows=[]
            for folder,name,content in (
                    ("93","A"*30,b"\x99\x88\x77\x66text"),
                    ("dsc","B"*32,b"dsch\x02\x00\x00\x00test")):
                path=root/"uuidtext"/folder/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(content)
                rows.append({"folder":folder,"file":name,"bytes":len(content),
                             "sha256":hashlib.sha256(content).hexdigest()})
            (root/"string-deps-inventory.json").write_text(json.dumps({"copies":rows}))
            verified,fingerprint=verify_metadata(root)
            self.assertEqual(len(verified),2)
            self.assertEqual(len(fingerprint),64)
            archive=root/"example.logarchive"
            archive.mkdir()
            self.assertEqual(safe_link_metadata(archive, verified),2)
            self.assertEqual((archive/"uuidtext"/"dsc"/("B"*32)).read_bytes(),
                             b"dsch\x02\x00\x00\x00test")
            # A tampered DSC cannot be silently accepted.
            (root/"uuidtext"/"dsc"/("B"*32)).write_bytes(b"bad")
            good,_=verify_metadata(root)
            self.assertEqual(len(good),1)

if __name__=="__main__":
    unittest.main()
