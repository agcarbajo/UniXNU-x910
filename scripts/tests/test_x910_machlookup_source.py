#!/usr/bin/env python3
"""Source guardrails for X910's non-DRM bootstrap lookup probe."""
from pathlib import Path
import re
import unittest

SRC=Path(__file__).resolve().parents[2]/"tools/x910-helper/x910-helper.m"
BEGIN="// One-shot lookup of original launchd MachServices"
END="// kctest write|read:"


class MachLookupSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        all_text=SRC.read_text()
        assert BEGIN in all_text and END in all_text
        cls.block=all_text.split(BEGIN,1)[1].split(END,1)[0]
        cls.source=all_text

    def test_fixed_original_machservice_allowlist(self):
        names=set(re.findall(r'@"(com\.apple\.[A-Za-z0-9._-]+)"',self.block))
        self.assertEqual(names,{
            "com.apple.fairplayd", "com.apple.fairplayd.xpc",
            "com.apple.fairplayd.versioned", "com.apple.unfreed",
            "com.apple.xpc.amsengagementd", "com.apple.fairplaydeviceidentityd",
            "com.apple.AppSSO.service-xpc", "com.apple.cfnetwork.AuthBrokerAgent",
            "com.apple.jetpackassetd.xpc", "com.apple.storekit.configuration.xpc",
        })
        self.assertIn("containsObject:name",self.block)
        self.assertIn("disallowed service",self.block)

    def test_only_lookup_no_message_or_license_exchange(self):
        self.assertIn('dlsym(RTLD_DEFAULT, "bootstrap_look_up")',self.block)
        self.assertIn("kr = lookup(",self.block)
        for prohibited in ("xpc_connection_send", "IOConnectCallMethod",
                           "IOConnectCallScalarMethod", "SecItemAdd", "fairplay_request"):
            self.assertNotIn(prohibited,self.block)
        self.assertIn("mach_port_deallocate",self.block)

    def test_owner_helper_command_exists(self):
        self.assertIn('isEqualToString:@"machlookup"',self.source)


if __name__=="__main__":
    unittest.main()
