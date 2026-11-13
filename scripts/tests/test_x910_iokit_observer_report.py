import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_iokit_observer_report import summarize, correlate_same_boot

class ReportTests(unittest.TestCase):
    def test_two_status_open_and_no_private_export(self):
        raw='''private account material SHOULD_NOT_EXPORT
iokitdiag v1 count=2 full=0 allocation_failed=0
iokitdiag seq=0 tick=123 pid=98765 op=1 phase=9 arg=0 kr=0x0 result=0xe00002c2 valid=1
iokitdiag seq=1 tick=124 pid=98765 op=2 phase=9 arg=22 kr=0x0 result=0x0 valid=0
'''
        r=summarize(raw)
        self.assertEqual(r['daemon_successful_opens'],0)
        self.assertEqual(r['daemon_successful_methods'],1)
        self.assertNotIn('98765',json.dumps(r))
        self.assertNotIn('SHOULD_NOT_EXPORT',json.dumps(r))

    def test_pending_snapshot_not_counted_as_complete(self):
        r=summarize('iokitdiag v1 count=1 full=0 allocation_failed=0\niokitdiag seq=0 pending=1')
        self.assertEqual(r['status'],'INCOMPLETE_OR_PENDING_SNAPSHOT')

    def test_exit_correlation_requires_matching_pid(self):
        raw='iokitdiag seq=0 tick=123 pid=98765 op=1 phase=9 arg=0 kr=0x0 result=0x0 valid=1'
        log='sheng-exit: fairplayd.A2[98765] status 0x0 reason ns 0 code 0x0'
        r=correlate_same_boot(raw,[log])
        self.assertEqual(r['matched_processes'][0]['successful_open_returns'],1)
        self.assertTrue(r['matched_processes'][0]['clean_exit'])
        self.assertNotIn('98765',json.dumps(r))
        self.assertFalse(correlate_same_boot(raw,[log.replace('98765','98766')])['matched_processes'])

if __name__=='__main__':unittest.main()
