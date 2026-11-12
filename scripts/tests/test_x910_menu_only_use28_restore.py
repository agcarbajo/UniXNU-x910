#!/usr/bin/env python3
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_menu_only_use28_restore import safe_recovery_gate
from x910_services_live import EXPECTED
from x910_postmach_esp_sha_verify import MAP

class MenuOnlyRestoreSafetyTests(unittest.TestCase):
    def sample(self):
        hashes={name:EXPECTED[key] for key,name in MAP.items()}
        hashes[MAP["menu"]]="b"*64
        return {"state":"recovery","connected_count":1,
                "esp_probe":"ok","twrp_version":"3.7.0",
                "battery_percent":"65","esp_hashes":hashes}
    def test_exact_known_test_menu_only_is_writable(self):
        device=self.sample()
        r=safe_recovery_gate(device,{k:True for k in MAP},"b"*64)
        self.assertTrue(r["menu_only_swap_safe"])
        self.assertEqual(r["esp"]["menu"],"DIFFERS")
        self.assertTrue(r["other_four_original"])
    def test_unknown_or_extra_mismatch_must_abort(self):
        d=self.sample()
        self.assertFalse(safe_recovery_gate(d,{k:True for k in MAP},"a"*64)["menu_only_swap_safe"])
        d["esp_hashes"][MAP["addon"]]="c"*64
        self.assertFalse(safe_recovery_gate(d,{k:True for k in MAP},"b"*64)["menu_only_swap_safe"])
    def test_fails_if_multiple_devices_or_battery_low(self):
        d=self.sample();d["connected_count"]=2
        self.assertFalse(safe_recovery_gate(d,{k:True for k in MAP},"b"*64)["menu_only_swap_safe"])
        d["connected_count"]=1;d["battery_percent"]="19"
        self.assertFalse(safe_recovery_gate(d,{k:True for k in MAP},"b"*64)["menu_only_swap_safe"])

if __name__=="__main__":
    unittest.main()
