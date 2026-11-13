#!/usr/bin/env python3
import plistlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_original_inventory import safe_original_plist,scan,safe_entitlements,ALLOWED_IMPORTS

class OriginalFairPlayInventoryTests(unittest.TestCase):
    def test_plist_redacts_command_args_and_only_keeps_known_services(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"com.apple.fairplayd.A2.plist"
            path.write_bytes(plistlib.dumps({
                "ProgramArguments":["/usr/libexec/fairplayd.A2","--credential=SECRET"],
                "KeepAlive":True,
                "MachServices":{"com.apple.fairplayd":True,
                                "com.apple.secret-token-abcdef":True}
            }))
            x=safe_original_plist(path)
            self.assertEqual(x["program_basename"],"fairplayd.A2")
            self.assertEqual(x["registered_services"],["com.apple.fairplayd"])
            self.assertNotIn("SECRET",str(x))

    def test_entitlement_values_are_not_exported(self):
        data=plistlib.dumps({
            "com.apple.private.fairplay": "SECRET_ACCOUNT_MATERIAL",
            "com.apple.private.iokit.client":True,
            "com.apple.private.attestation":True})
        with patch("x910_fairplay_original_inventory.subprocess.run",
                   return_value=SimpleNamespace(stdout=data,returncode=0)):
            out=safe_entitlements(Path("/tmp/nonexistent-safe-test"))
        self.assertTrue(out["fairplay_keyname_present"])
        self.assertTrue(out["iokit_keyname_present"])
        self.assertTrue(out["sik_or_attestation_keyname_present"])
        self.assertNotIn("SECRET_ACCOUNT_MATERIAL",str(out))

    def test_symbol_allowlist_is_fixed(self):
        self.assertIn("IOServiceOpen",ALLOWED_IMPORTS)
        self.assertIn("xpc_connection_create_mach_service",ALLOWED_IMPORTS)
        self.assertTrue(all(isinstance(x,str) for x in ALLOWED_IMPORTS))

    def test_only_exact_basenames_are_discovered(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            (p/"fairplayd.A2").write_bytes(b"TEST")
            (p/"fairplayd.A2-copy").write_bytes(b"TEST")
            got=scan(p)
            self.assertEqual(len(got["files"]),1)
            self.assertEqual(got["files"][0][0],"fairplayd.A2")

if __name__=="__main__":
    unittest.main()
