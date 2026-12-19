import json
from pathlib import Path
import sys
import unittest
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_postiokit_report import analyze,analyze_ams,public_names,analyze_boot
class ReportTests(unittest.TestCase):
 def test_private_ids_not_exported_and_port_is_presence(self):
  s='v1 count=3 full=0 allocation_failed=0\n'
  s+='iokitdiag seq=0 tick=987654 pid=54321 op=8 phase=0 arg=21 kr=0x0 result=0x0 valid=0 tid=98765\n'
  s+='iokitdiag seq=1 tick=987655 pid=54321 op=7 phase=9 arg=26 kr=0x1 result=0x0 valid=0 tid=98765\n'
  s+='iokitdiag seq=2 tick=987656 pid=54321 op=5 phase=9 arg=1 kr=0x0 result=0x0 valid=0 tid=98765\n'
  r=analyze(s);self.assertTrue(r['processes'][0]['exit1_requested']);self.assertTrue(r['processes'][0]['trace'][1]['port_present'])
  for private in ('54321','98765','987654'):self.assertNotIn(private,json.dumps(r))
 def test_exit_offsets_not_interpreted_as_errors(self):
  s='v1 count=4 full=0 allocation_failed=0\n'
  for seq,op,phase,arg,status in [(0,8,0,21,0),(1,5,9,1,0),(2,10,0,3,0),(3,10,1,1,0x1234)]:
   s+=f'iokitdiag seq={seq} tick=987654 pid=54321 op={op} phase={phase} arg={arg} kr={hex(status)} result=0x0 valid=0 tid=98765\n'
  r=analyze(s);p=r['processes'][0]
  self.assertEqual(p['exit_executable_offsets'],[{'frame':1,'offset':'0x1234'}])
  self.assertEqual(p['exit_unwind'],[{'frames_examined':3,'error':0,'base_present':False}]);self.assertEqual(p['error_categories'],[])
  for secret in ('54321','98765'):self.assertNotIn(secret,json.dumps(r))
 def test_registry_failure_before_checkpoint_is_not_discarded(self):
  s='v1 count=1 full=0 allocation_failed=0\n'
  s+='iokitdiag seq=0 tick=987654 pid=54321 op=14 phase=9 arg=2 kr=0x0 result=0x0 valid=0 tid=98765\n'
  r=analyze(s);p=r['processes'][0]
  self.assertFalse(p['checkpoint_reached'])
  self.assertEqual(p['registry_availability'],[{'lookup':'product_id','present':False}])
  self.assertNotIn('54321',json.dumps(r));self.assertNotIn('98765',json.dumps(r))
 def test_dispatch_contains_only_relative_code_metadata(self):
  s='v1 count=2 full=0 allocation_failed=0\n'
  s+='iokitdiag seq=0 tick=987654 pid=54321 op=15 phase=0 arg=21 kr=0x1 result=0x0 valid=1 tid=98765\n'
  s+='iokitdiag seq=1 tick=987655 pid=54321 op=15 phase=1 arg=1 kr=0x1234 result=0x15 valid=1 tid=98765\n'
  r=analyze(s);p=r['processes'][0]
  self.assertEqual(p['dispatch_client_flags'],[{'selector':21,'fairplay_client_class':True,'userclient_2022':False}])
  self.assertEqual(p['dispatch_targets'],[{'selector':21,'module':'reference_fairplay_text_range','code_offset':'0x1234'}])
  self.assertNotIn('54321',json.dumps(r));self.assertNotIn('98765',json.dumps(r))
 def test_inner_operation_error_is_separate_from_transport(self):
  s='v1 count=1 full=0 allocation_failed=0\n'
  s+='iokitdiag seq=0 tick=987654 pid=54321 op=16 phase=9 arg=21 kr=0xe00002c9 result=0x0 valid=1 tid=98765\n'
  p=analyze(s)['processes'][0]
  self.assertEqual(p['selector21_reported_statuses'],[{'status':'0xe00002c9','field_available':True}])
  self.assertEqual(p['error_categories'],[])
 def test_boot_results_and_continuation_are_not_misreported(self):
  s='boot_v1 count=2 fullmask=4\nbootseq=0 kind=1 phase=9 caller=0x1234 tick=987654 value=0\nbootseq=1 kind=2 phase=9 caller=0x5678 tick=987655 value=0\n'
  r=analyze_boot(s);self.assertEqual(r['status'],'COMPLETE');self.assertTrue(r['clock_saturated']);self.assertIs(r['events'][0]['service_present'],False);self.assertEqual(r['events'][1]['seconds'],0)
  self.assertNotIn('987654',json.dumps(r));self.assertEqual(analyze_boot('')['status'],'UNAVAILABLE')
  s='v1 count=2 full=0 allocation_failed=0\niokitdiag seq=0 tick=1 pid=54321 op=18 phase=0 arg=0 kr=0x0 result=0x0 valid=0 tid=98765\niokitdiag seq=1 tick=2 pid=54321 op=3 phase=9 arg=368 kr=0xfffffffe result=0x0 valid=0 tid=98765\n'
  p=analyze(s)['processes'][0];self.assertEqual(p['error_categories'],[]);self.assertEqual(p['trace'][0]['return_convention'],'EJUSTRETURN')
 def test_ams_task_completion(self):
  s='amsdiag event=1.2 state=1 task=8\namsdiag event=2.2 state=2 task=8\noslogbg events 5 lines 2 bad_header 3'
  r=analyze_ams(s);self.assertEqual(r['tasks_encoding_with_finish'],1);self.assertEqual(r['quality']['bad_header'],3)
 def test_lp64_trap_name_does_not_take_disabled_fallback(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   files={'bsd/kern/syscalls.master':'1 AUE_EXIT ALL { void exit(int rval); }',
     'osfmk/kern/syscall_sw.c':'/* 47 */ MACH_TRAP(mach_msg2_trap,8,16,x),\n/* 47 */ MACH_TRAP(kern_invalid,0,0,x)',
     'bsd/sys/errno.h':'#define EINVAL 22', 'osfmk/mach/message.h':'#define MACH_SEND_INVALID_DEST 0x10000003',
     'osfmk/mach/kern_return.h':'#define KERN_SUCCESS 0'}
   for name,text in files.items():
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
   names,traps,errors=public_names(root)
   self.assertEqual(names[1],'exit');self.assertEqual(traps[47],'mach_msg2_trap')
 def test_output_sizes_are_counts_not_errors(self):
  s='v1 count=2 full=0 allocation_failed=0\n'
  s+='iokitdiag seq=0 tick=1 pid=54321 op=9 phase=6 arg=21 kr=0x228 result=0x0 valid=0 tid=98765\n'
  s+='iokitdiag seq=1 tick=2 pid=54321 op=9 phase=7 arg=21 kr=0x228 result=0x0 valid=0 tid=98765\n'
  r=analyze(s);self.assertEqual(r['output_shapes'][0]['reported_inband_bytes'],552)
  self.assertNotIn('54321',json.dumps(r));self.assertEqual(r['processes'],[])
 def test_mig_category_is_reported_only_after_successful_reply_delivery(self):
  events=[(2,0,0x202),(1,0,0x202),(2,0x10004002,0x202),(2,0,3)]
  rows='v1 count=4 full=0 allocation_failed=0\n'+''.join(
      f'iokitdiag seq={i} tick={i} pid=54321 op=27 phase=9 arg={direction} kr={status:#x} result={envelope:#x} valid=1 tid=98765\n'
      for i,(direction,status,envelope) in enumerate(events))
  replies=analyze(rows)['helper_mescal_delivery']
  self.assertEqual([r['mig_reply'] for r in replies],['bad_id',None,None,None])
  self.assertEqual([r['envelope'] for r in replies],['short_simple']*3+['longer_simple'])
if __name__=='__main__':unittest.main()
