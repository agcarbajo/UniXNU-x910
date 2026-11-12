"""Exercise the actual C12 display formatter with bounded host buffers."""
from pathlib import Path
import re,subprocess
ROOT=Path(__file__).resolve().parents[1]
text=(ROOT/'ci-worktree/ci/X910LegacyDisplayProbe.cpp').read_text()
a=text.index('static void x910_display_snapshot(');b=text.index('void native_legacy_display_probe(void);',a)
globals='\n'.join(re.findall(r'^volatile (?:uint32_t|uint64_t|int) [^;]+;',text,re.M))
prefix='''#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define NATIVE_LEGACY_FRAMES 32
struct PE_Video {unsigned long v_baseAddr,v_width,v_height,v_rowBytes,v_depth,v_display,v_rotate;};
static int PE_current_console(PE_Video *v){*v={0x9fe00000,2960,1848,11840,32,1,0};return 0;}
'''
main='''int main(){
 struct {char before[16],out[1800],after[16];} data;
 memset(&data,'Z',sizeof(data));strcpy(data.out,"exit");
 native_legacy_stage=10;native_legacy_start_result=1;native_legacy_registration_calls=1;
 x910_display_snapshot(data.out,sizeof(data.out));
 assert(strstr(data.out,"DISPLAY stage=10") && strstr(data.out,"start=1 reg=1"));
 assert(strstr(data.out,"VIDEO err=0 base=9fe00000 2960x1848 stride=11840 depth=32 display=1 rotate=0"));
 for(unsigned i=0;i<16;++i)assert(data.before[i]=='Z'&&data.after[i]=='Z');
 strcpy(data.out,"exit");x910_display_snapshot(data.out,6);assert(strlen(data.out)<6);
 x910_display_snapshot(nullptr,0);
}
'''
out=ROOT/'artifacts/native-ram-block-diagnostic/c12-display';out.mkdir(exist_ok=True)
(out/'snapshot-test.cpp').write_text(prefix+globals+text[a:b]+main)
subprocess.run(['clang++','-std=c++2b','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-pie','-no-pie',out/'snapshot-test.cpp','-o',out/'snapshot-test'],check=True)
subprocess.run([out/'snapshot-test'],check=True)
(out/'snapshot-test.txt').write_text('PASS: actual display formatter, live state values, PE video, truncation and buffer guards\n')
print((out/'snapshot-test.txt').read_text(),end='')
