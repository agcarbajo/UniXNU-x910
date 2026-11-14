from pathlib import Path
import shutil,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_prepare_preinit_observer import instrument_exec
class PreinitObserverTests(unittest.TestCase):
 def test_only_target_exec_marked_and_original_name_update_preserved(self):
  original="""
void
set_proc_name(struct image_params *imgp, proc_t p)
{
 uint64_t buflen=imgp->length;
\tp->p_comm[buflen] = '\\0';
 set_crash_behavior_from_bootarg(p);
}
"""
  code='''#include <string.h>
#include <stdint.h>
#include <assert.h>
struct image_params {uint64_t length;};
struct proc {char p_comm[17];int pid;};typedef struct proc *proc_t;
static unsigned marked,calls;
int proc_pid(proc_t p) {return p->pid;}
void x910_pre_arm(unsigned pid) {marked=pid;}
void set_crash_behavior_from_bootarg(proc_t p) {(void)p;calls++;}
'''+instrument_exec(original)+'''
int main(void) {
 struct proc p={.pid=42};struct image_params i={sizeof("fairplayd.A2")-1};strcpy(p.p_comm,"fairplayd.A2");
 set_proc_name(&i,&p);assert(marked==42 && calls==1 && !strcmp(p.p_comm,"fairplayd.A2"));
 marked=0;i.length=5;strcpy(p.p_comm,"other");set_proc_name(&i,&p);
 assert(marked==0 && calls==2 && !strcmp(p.p_comm,"other"));
}
'''
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.c').write_text(code)
   subprocess.run([shutil.which('clang'),'-O2','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True,capture_output=True)
   subprocess.run([str(p/'test')],check=True,capture_output=True)
 def test_unknown_exec_source_rejected(self):
  with self.assertRaises(ValueError):instrument_exec('unexpected')
if __name__=='__main__':unittest.main()
