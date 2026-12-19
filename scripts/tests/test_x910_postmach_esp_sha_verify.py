#!/usr/bin/env python3
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_postmach_esp_sha_verify import assess, MAP
from x910_services_live import EXPECTED, twrp_report

class PostMachShaTests(unittest.TestCase):
    def test_all_five_approved(self):
        device={"state":"recovery","esp_probe":"ok",
                "esp_hashes":{filename: EXPECTED[k] for k,filename in MAP.items()}}
        result=assess(device,{k:True for k in MAP})
        self.assertTrue(result["exact_use28_restored"])
        self.assertEqual(result["approved_count"],5)
        self.assertEqual(result["status"],"VERIFIED_USE28_RECOVERED")
        self.assertNotIn(EXPECTED["adt"],str(result))
    def test_one_replaced_trust_is_not_recovered(self):
        device={"state":"recovery","esp_probe":"ok",
                "esp_hashes":{filename: EXPECTED[k] for k,filename in MAP.items()}}
        device["esp_hashes"][MAP["trust"]]="0"*64
        result=assess(device,{k:True for k in MAP})
        self.assertEqual(result["esp"]["trust"],"DIFFERS")
        self.assertEqual(result["approved_count"],4)
        self.assertFalse(result["exact_use28_restored"])
    def test_missing_or_unmounted_is_not_a_pass(self):
        self.assertFalse(assess({"state":"recovery","esp_probe":"failed_readonly_mount_or_hash"},
                                {k:True for k in MAP})["exact_use28_restored"])
        self.assertFalse(assess({"state":"device","esp_probe":"ok"},
                                {k:True for k in MAP})["exact_use28_restored"])

    @patch("x910_services_live.recovery_details")
    def test_live_check_uses_shared_readonly_probe_and_requires_approved_hashes(self, probe):
        probe.return_value = {
            "state": "recovery", "esp_probe": "ok", "battery_percent": "45",
            "twrp_version": "3.7.1_12-0",
            "esp_hashes": {MAP[role]: digest for role, digest in EXPECTED.items()},
        }
        self.assertEqual(twrp_report("adb"), {
            "esp_all_match": True, "battery": "45", "version": "3.7.1_12-0",
        })
        probe.assert_called_once_with("adb")
        probe.return_value["esp_hashes"][MAP["adt"]] = "0" * 64
        self.assertFalse(twrp_report("adb")["esp_all_match"])
        probe.return_value.update(state="unexpected_recovery_device", esp_hashes={
            MAP[role]: digest for role, digest in EXPECTED.items()
        })
        self.assertFalse(twrp_report("adb")["esp_all_match"])

if __name__=="__main__":
    unittest.main()
