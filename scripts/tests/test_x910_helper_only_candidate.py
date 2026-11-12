#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_helper_only_candidate import verified_metadata, EXPECTED_ORIGINAL_HELPER_SHA256


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.approved=root/"approved";self.approved.mkdir()
        self.candidate=root/"candidate";self.candidate.mkdir()
        self.stage=root/"x910-helper";self.stage.write_bytes(b"DIAGNOSTIC_HELPR")
        self.old={
            "input_addon_sha256":"a","input_trust_sha256":"b",
            "os_image":"same","launchd_cache":{"output_sha256":"x"},
            "supplicant_cdhash":"same","wifi_files":{"bin/foo":"same"},
            "added_trust_hashes":["old","unchanged"],
            "gpuaddon_sha256":"oldaddon","trustcache_sha256":"oldtrust",
        }
        self.updated={**self.old,"added_trust_hashes":["new","unchanged"],
                      "gpuaddon_sha256":"newaddon","trustcache_sha256":"newtrust"}
        (self.approved/"wifi-addon.json").write_text(json.dumps(self.old))
        (self.candidate/"wifi-addon.json").write_text(json.dumps(self.updated))
        self.comparison={
            "status":"COMPLETE","approved_entries":6589,"candidate_entries":6589,
            "entry_change_classes":{"owned_helper":1},
            "same_trustcache":False,"candidate_addon_sha256":"newaddon",
            "candidate_trust_sha256":"newtrust",
        }
    def tearDown(self):
        self.tmp.cleanup()

    def validate(self,comp=None):
        from unittest.mock import patch
        c=comp or self.comparison
        with patch("x910_helper_only_candidate.compare",return_value=c),\
             patch("x910_helper_only_candidate.digest",
                   side_effect=lambda x:EXPECTED_ORIGINAL_HELPER_SHA256
                       if "apps53-user" in str(x) else "newbinary"),\
             patch("x910_helper_only_candidate.inspect_addon",
                   return_value={"matching_helper_entries":[
                       {"entry":"wifi-bin/x910-helper","sha256":"newbinary"}]}):
            return verified_metadata(self.candidate,self.approved,self.stage,Path(self.tmp.name))

    def test_passes_exact_single_helper_and_new_trust_hash(self):
        r=self.validate()
        self.assertEqual(r["status"],"PASS_HELPER_ONLY_CANDIDATE_MAC_ONLY")
        self.assertTrue(r["helper_embedded_matches_signed_stage"])

    def test_refuses_any_unexpected_entry(self):
        comp={**self.comparison,"entry_change_classes":{"owned_helper":1,"other_addon_entry":1}}
        self.assertEqual(self.validate(comp)["status"],"ABORT_UNEXPECTED_ADDON_CHANGES")

    def test_refuses_manifest_changes(self):
        self.updated["launchd_cache"]={"output_sha256":"different"}
        (self.candidate/"wifi-addon.json").write_text(json.dumps(self.updated))
        self.assertEqual(self.validate()["status"],"ABORT_MANIFEST_CHANGED")

    def test_refuses_unmodified_trust(self):
        comp={**self.comparison,"same_trustcache":True}
        self.assertEqual(self.validate(comp)["status"],"ABORT_CANDIDATE_TRUST_INCOMPLETE")


if __name__=="__main__":
    unittest.main()
