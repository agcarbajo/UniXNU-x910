"""Exercise the actual C9 checkpoint and both late-patch build passes locally."""
from pathlib import Path
import subprocess, shutil

root=Path(__file__).resolve().parents[1]
base=root/'artifacts/native-ram-block-diagnostic/c8-patch-chain'
work=root/'artifacts/native-ram-block-diagnostic/c9-patch-chain'
work.mkdir(exist_ok=True)
for name in ('bsd/kern/X910UIExitProbe.inc','osfmk/arm64/X910StackReport.inc'):
    (work/name).unlink(missing_ok=True)  # Generated test fixtures from a prior run.
for directory in ('bsd','osfmk'):
    shutil.copytree(base/directory,work/directory,dirs_exist_ok=True)
def apply(patch, reverse=False):
    includes=['bsd/kern/kern_exec.c','bsd/kern/kern_exit.c','bsd/kern/bsd_init.c',
              'bsd/kern/X910UIExitProbe.inc','osfmk/arm64/sleh.c',
              'osfmk/arm64/X910UserFault.inc','osfmk/arm64/X910UserlandProbe.inc','osfmk/arm64/X910StackReport.inc']
    subprocess.run(['git','apply',*(['-R'] if reverse else []),
                    *['--include='+n for n in includes],str(patch)],cwd=work,check=True)
apply(base/'zzzzzz-x910-userland-probe.patch',True)
current=root/'ci-worktree/ci/x910-userland-probe.patch'
apply(current)
names=['zzzz-x910-user-fault.patch','zzzzz-x910-watchdog-policy.patch']
patches=[base/n for n in names]+[current]
# zzz/zzy also participate in the real second-pass reversal.
older=root/'artifacts/native-ram-block-diagnostic/c5-patch-chain/patches'
patches=[older/'zzy-native-gpu-addon-mount.patch',older/'zzz-boot-progress.patch']+patches
for _ in range(2):
    for patch in reversed(patches): apply(patch,True)
    for patch in patches: apply(patch)
(work/'second-pass-test.txt').write_text('PASS: two complete C9/C7/C6/zzz/zzy removal/reapplication cycles\n')
prefix=r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <setjmp.h>
#include <stdarg.h>
static int option,present,selfpid=138,formats;
volatile int native_mobile_graphics_load_status=-1;
static jmp_buf jump;
static char output[2048];
static int PE_parse_boot_argn(const char *name,void *out,int n) {
 assert(!strcmp(name,"x910-ui-exit") && n==sizeof(int));*(int *)out=option;return present;
}
int proc_selfpid(void){return selfpid;}
void x910_fault_critical_exit(int pid,char *out,unsigned long capacity) {
 ++formats;assert(pid==138 || pid==56);size_t n=strlen(out);
 snprintf(out+n,capacity-n,"\nEL0 test record");
}
static __attribute__((noreturn,format(printf,1,2))) void panic(const char *fmt,...) {
 va_list ap;va_start(ap,fmt);vsnprintf(output,sizeof(output),fmt,ap);va_end(ap);longjmp(jump,1);
}
'''
main=r'''
static void display_observer(char *out,unsigned long capacity) {
 size_t n=strlen(out);snprintf(out+n,capacity-n,"\nDISPLAY TEST");
}
int main(void) {
 x910_ui_exit_probe(138,"SpringBoard",5,2,5,0);assert(!formats);
 present=1;option=0;x910_ui_exit_probe(138,"SpringBoard",5,2,5,0);assert(!formats);
 option=3;x910_ui_exit_probe(138,"SpringBoard",5,2,5,0);assert(!formats);
 option=1;x910_ui_exit_probe(56,"backboardd",6,2,6,0);assert(!formats);
 x910_ui_set_display_observer(display_observer);
 x910_ui_exit_probe(95,"xpcproxy",0,0,0,0);assert(!formats);
 if(!setjmp(jump)){x910_ui_exit_probe(138,"SpringBoard",5,2,5,"observed reason");assert(0);}
 assert(formats==1 && strstr(output,"SpringBoard[138] rv=5 ns=2 code=5 self=138"));
 assert(strstr(output,"reason: observed reason") && strstr(output,"EL0 test record"));
 assert(strstr(output,"DISPLAY family_load=-1 observer=1") && strstr(output,"DISPLAY TEST"));
 option=2;
 if(!setjmp(jump)){x910_ui_exit_probe(56,"backboardd",6,2,6,0);assert(0);}
 assert(formats==2 && strstr(output,"backboardd[56]") && strstr(output,"reason: unavailable"));
 option=1;char longreason[3000];memset(longreason,'x',sizeof(longreason));longreason[2999]=0;
 if(!setjmp(jump)){x910_ui_exit_probe(138,"SpringBoard",0,0,0,longreason);assert(0);}
 assert(strlen(output)<1800 && strstr(output,"EL0 test record"));
 x910_ui_set_display_observer(NULL);
 if(!setjmp(jump)){x910_ui_exit_probe(138,"SpringBoard",5,2,5,0);assert(0);}
 assert(strstr(output,"DISPLAY family_load=-1 observer=0") && !strstr(output,"DISPLAY TEST"));
 puts("PASS: opt-in, target filtering, both modes, original reason/exit values, null and bounded descriptions");
}
'''
(work/'host-test.c').write_text(prefix+(root/'ci-worktree/ci/X910UIExitProbe.inc').read_text()+main)
print(work)
