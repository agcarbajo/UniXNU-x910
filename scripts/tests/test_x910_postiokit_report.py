import json
from pathlib import Path
import sys
import unittest
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_postiokit_report import analyze,analyze_ams,public_names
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
if __name__=='__main__':unittest.main()
