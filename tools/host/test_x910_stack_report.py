"""Check the real overflow formatter, stack header patch and two late-patch passes."""
from pathlib import Path
import shutil,subprocess
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/native-ram-block-diagnostic/c11-stack'
work=OUT/'chain';base=ROOT/'artifacts/native-ram-block-diagnostic/c8-patch-chain'
for name in ('bsd/kern/X910UIExitProbe.inc','osfmk/arm64/X910StackReport.inc'):
    (work/name).unlink(missing_ok=True)  # Generated test fixtures only.
for name in ('bsd','osfmk'):shutil.copytree(base/name,work/name,dirs_exist_ok=True)
includes=['bsd/kern/kern_exec.c','bsd/kern/kern_exit.c','bsd/kern/bsd_init.c','bsd/kern/X910UIExitProbe.inc',
          'osfmk/arm64/sleh.c','osfmk/arm64/X910UserFault.inc','osfmk/arm64/X910UserlandProbe.inc','osfmk/arm64/X910StackReport.inc']
def apply(p,reverse=False):subprocess.run(['git','apply',*(['-R'] if reverse else []),*['--include='+n for n in includes],str(p)],cwd=work,check=True)
apply(base/'zzzzzz-x910-userland-probe.patch',True)
current=ROOT/'ci-worktree/ci/x910-userland-probe.patch';apply(current)
older=ROOT/'artifacts/native-ram-block-diagnostic/c5-patch-chain/patches'
chain=[older/'zzy-native-gpu-addon-mount.patch',older/'zzz-boot-progress.patch',base/'zzzz-x910-user-fault.patch',base/'zzzzz-x910-watchdog-policy.patch',current]
for _ in range(2):
    for p in reversed(chain):apply(p,True)
    for p in chain:apply(p)
header=OUT/'patch-test';patch=ROOT/'ci-worktree/ci/x910-kernel-stack.patch'
(header/'osfmk/mach/arm/vm_param.h').write_bytes((OUT/'vm_param.h').read_bytes())
subprocess.run(['git','apply',str(patch)],cwd=header,check=True)
subprocess.run(['git','apply','-R',str(patch)],cwd=header,check=True)
(OUT/'chain-test.txt').write_text('PASS: stack-size patch and two late-patch removal/reapplication cycles\n')
source='\n'.join(line for line in (ROOT/'ci-worktree/ci/X910StackReport.inc').read_text().splitlines() if not line.startswith('#include'))
prefix=r'''
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <stdlib.h>
#define uint64_t unsigned long long
typedef uintptr_t vm_offset_t;
typedef struct {uint64_t fp;} arm_saved_state_t;
static uint64_t get_saved_state_fp(arm_saved_state_t *s){return s->fp;}
static unsigned reads,fail_copy;
static size_t ml_nofault_copy(vm_offset_t from,vm_offset_t to,size_t n){++reads;if(fail_copy)return 0;memcpy((void *)to,(const void *)from,n);return n;}
'''
main=r'''
int main(int argc,char **argv){
 assert(argc==2);int mode=atoi(argv[1]);
 static _Alignas(16) uint64_t frames[4];
 frames[0]=(uintptr_t)&frames[2];frames[1]=0x1234;frames[2]=0;frames[3]=0x5678;
 uintptr_t bottom=(uintptr_t)frames,top=bottom+sizeof(frames);
 arm_saved_state_t state={(uint64_t)bottom};
 if(mode==1)state.fp+=1;
 if(mode==2)fail_copy=1;
 if(mode==3)frames[0]=bottom;
 const char *out=x910_stack_overflow_report(&state,bottom,top);
 assert(strstr(out,"probable overflow") && strlen(out)<900);
 if(mode==0){assert(reads==2 && strstr(out,"1234 5678"));}
 if(mode==1){assert(!reads);}
 if(mode==2){assert(reads==1 && !strstr(out,"1234"));}
 if(mode==3){assert(reads==1 && strstr(out,"1234") && !strstr(out,"5678"));}
 assert(strstr(x910_stack_overflow_report(&state,bottom,top),"capture busy"));
}
'''
(OUT/'host-report.c').write_text(prefix+source+main)
subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-pie','-no-pie',OUT/'host-report.c','-o',OUT/'host-report'],check=True)
for mode in range(4):subprocess.run([OUT/'host-report',str(mode)],check=True)
(OUT/'host-report-test.txt').write_text('PASS: bounded real formatter; valid frames, unaligned FP, failed nofault read, cyclic chain and busy guard\n')
print((OUT/'chain-test.txt').read_text()+(OUT/'host-report-test.txt').read_text(),end='')
