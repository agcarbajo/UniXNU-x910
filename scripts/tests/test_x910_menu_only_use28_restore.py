#!/usr/bin/env python3
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_menu_only_use28_restore import safe_recovery_gate, compose_restoration_shell, error_category, parse_sda36_mounts
from x910_services_live import EXPECTED
from x910_postmach_esp_sha_verify import MAP

class MenuOnlyRestoreSafetyTests(unittest.TestCase):
    def sample(self):
        hashes={name:EXPECTED[key] for key,name in MAP.items()}
        hashes[MAP["menu"]]="b"*64
        return {"state":"recovery","connected_count":1,
                "esp_probe":"ok","twrp_version":"3.7.0",
                "battery_percent":"65","esp_hashes":hashes}
    def test_only_exact_stale_ro_mount_is_eligible_to_unmount(self):
        raw=("9 1 8:36 / /tmp/x910-github-preflight ro,relatime - vfat /dev/block/sda36 rw\n"
             "10 1 8:37 / /secret/path rw - ext4 /dev/block/sda37 rw\n")
        mounts=parse_sda36_mounts(raw,"8:36")
        self.assertEqual(mounts,[{
            "target":"/tmp/x910-github-preflight",
            "readonly":True,"fstype":"vfat"}])
        raw2="12 1 8:36 / /mnt/private rw - vfat /dev/block/sda36 rw\n"
        self.assertNotEqual(parse_sda36_mounts(raw2,"8:36"),mounts)
        with self.assertRaises(RuntimeError):
            parse_sda36_mounts(raw,"bad")

    def test_writer_checks_all_four_originals_and_exact_target(self):
        old="b"*64
        program=compose_restoration_shell(old)
        for key in ("kernel","adt","addon","trust","menu"):
            self.assertIn(EXPECTED[key],program)
        self.assertIn(old,program)
        self.assertIn('TARGET="$D/EFI/UniXNU/unixnu.toml"',program)
        self.assertIn('mv -f "$STAGE" "$TARGET"',program)
        self.assertIn('mount -t vfat -o rw /dev/block/sda36',program)
        self.assertIn('echo X910_VERIFIED_MENU',program)
        self.assertNotIn("sda37",program)

    def test_rejects_nonsha_and_categorizes_safe_error(self):
        with self.assertRaises(ValueError):
            compose_restoration_shell("x;rm -rf /")
        self.assertEqual(error_category("mount: Read-only file system"),"ESP_MOUNT_READONLY")
        self.assertEqual(error_category("No space left on device"),"NO_SPACE")
        self.assertNotIn("APPLE_PASSWORD",error_category("APPLE_PASSWORD"))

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
