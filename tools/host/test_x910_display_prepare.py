"""Compile and exercise the actual display copy-context gate with C++23 warnings."""
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]
text=(ROOT/'ci-worktree/ci/X910LegacyDisplayProbe.cpp').read_text()
a=text.index('bool native_legacy_prepare_scanout(void) {')
b=text.index('__attribute__((noinline)) void native_legacy_display_checkpoint',a)
out=ROOT/'artifacts/native-ram-block-diagnostic/c10-display'
prefix='''#include <stdint.h>
#include <assert.h>
static volatile uint32_t native_legacy_prepare_calls,native_legacy_prepare_reason;
static bool irq,enabled=true;
static bool ml_at_interrupt_context(){return irq;}
static bool ml_get_interrupts_enabled(){return enabled;}
'''
main='''int main(){
 assert(native_legacy_prepare_scanout());assert(native_legacy_prepare_reason==0);
 irq=true;assert(!native_legacy_prepare_scanout());assert(native_legacy_prepare_reason==1);
 irq=false;enabled=false;assert(!native_legacy_prepare_scanout());assert(native_legacy_prepare_reason==2);
 assert(native_legacy_prepare_calls==3);
}
'''
(out/'prepare-test.cpp').write_text(prefix+text[a:b]+main)
subprocess.run(['clang++','-std=c++2b','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-pie','-no-pie',out/'prepare-test.cpp','-o',out/'prepare-test'],check=True)
subprocess.run([out/'prepare-test'],check=True)
(out/'prepare-test.txt').write_text('PASS: actual copy gate compiled with C++23 warnings; ordinary/IRQ/masked contexts and counter validated\n')
print((out/'prepare-test.txt').read_text(),end='')
