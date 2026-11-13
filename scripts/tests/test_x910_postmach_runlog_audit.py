#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_postmach_runlog_audit import audit_lines,audit_file


class OfflineAuditTests(unittest.TestCase):
    def test_stage_order_without_exporting_secret_content(self):
        d=audit_lines([
            'password=TOPSECRET wifi serial 123',
            'restoring use28',
            'mount: EBUSY path=/private/hidden',
            'RESTORE-DONE',
            'ROUND-DONE'
        ])
        self.assertEqual([x["event"] for x in d["sanitized_stage_sequence"]],
                         ["restore_use28_invoked","mount_busy",
                          "restore_finished_message","round_finished"])
        self.assertNotIn("TOPSECRET",json.dumps(d))
        self.assertNotIn("/private/hidden",json.dumps(d))

    def test_bounded_missing_and_basic_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.log"
            self.assertEqual(audit_file(p)["status"],"ABSENT")
            p.write_text("RUN-ADT-FAILED\nFairPlayIOKit\n")
            got=audit_file(p)
            self.assertEqual(got["status"],"COMPLETE")
            self.assertEqual(got["counts"]["run_adt_failed"],1)
            self.assertEqual(got["counts"]["fairplay"],1)


if __name__=="__main__":
    unittest.main()
