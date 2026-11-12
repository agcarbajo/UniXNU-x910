#!/usr/bin/env python3
import json
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_fairplay_mach_probe_round import (
    extract_mach_response, ENDPOINTS, PHASES, MAX_ROUND_SECONDS)


class MachBootProbeTests(unittest.TestCase):
    def test_parses_single_exact_endpoint_and_code(self):
        msg=("X910HELPER 1794500000\n"
             "machlookup com.apple.fairplayd.xpc: kr 0x44e present=0\n"
             "END\n")
        r=extract_mach_response(msg,"com.apple.fairplayd.xpc")
        self.assertEqual(r,{"response_decoded":True,
                            "mach_result_hex":"0x44e",
                            "mach_endpoint_available":False})
        self.assertNotIn("X910HELPER",json.dumps(r))

    def test_fail_closed_on_missing_or_duplicate_result(self):
        self.assertEqual(extract_mach_response("END",
                 "com.apple.unfreed"),{"response_decoded":False})
        raw=("machlookup com.apple.fairplayd: kr 0x0 present=1\n"*2)
        self.assertFalse(extract_mach_response(raw,"com.apple.fairplayd")["response_decoded"])

    def test_five_allowlisted_only_and_recovery_budget(self):
        self.assertEqual(len(ENDPOINTS),5)
        self.assertEqual(PHASES,("before","appstore","music"))
        self.assertGreater(MAX_ROUND_SECONDS,720)
        self.assertLess(MAX_ROUND_SECONDS,1800)
        self.assertNotIn("com.apple.account",str(ENDPOINTS))


if __name__=="__main__":
    unittest.main()
