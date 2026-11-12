"""Exercise the real UFS/Data display gate and validate the pre-launch ordering."""
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]
text=(ROOT/'ci-worktree/ci/X910LegacyDisplayProbe.cpp').read_text()
a=text.index('static bool x910_display_wait_for_data(void) {')
b=text.index('void native_legacy_display_late_probe(void) {',a)
prefix='''#include <assert.h>
#include <string.h>
static unsigned x910_display_data_ready,rootValue;
static bool present=true;
static bool PE_parse_boot_argn(const char *name,void *out,unsigned n){assert(!strcmp(name,"native-ufs-root")&&n==sizeof(unsigned));if(present)*(unsigned *)out=rootValue;return present;}
'''
main='''int main(){
 rootValue=0;x910_display_data_ready=0;assert(!x910_display_wait_for_data());
 rootValue=1;assert(x910_display_wait_for_data());
 x910_display_data_ready=1;assert(!x910_display_wait_for_data());
 rootValue=0;assert(!x910_display_wait_for_data());
 present=false;rootValue=1;x910_display_data_ready=0;assert(!x910_display_wait_for_data());
}
'''
out=ROOT/'artifacts/native-ram-block-diagnostic/c13-iosurface'
(out/'gate-test.cpp').write_text(prefix+text[a:b]+main)
subprocess.run(['clang++','-std=c++2b','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-pie','-no-pie',out/'gate-test.cpp','-o',out/'gate-test'],check=True)
subprocess.run([out/'gate-test'],check=True)
assert text.index('if(x910_display_wait_for_data())')<text.index('IOService *display=pendingLegacyDisplay;')
kernel=(ROOT/'artifacts/native-ram-block-diagnostic/c11-stack/chain/bsd/kern/kern_exec.c').read_text()
assert kernel.index('if (data_error) panic("X910 DATA MOUNT:')<kernel.index('x910_display_after_data();')<kernel.index('int x910_watchdog_mode=0;')
(out/'gate-test.txt').write_text('PASS: real gate for restore/UFS and Data readiness; pending object retained before Data; completion hook after successful Data mount before launch policy/exec\n')
print((out/'gate-test.txt').read_text(),end='')
