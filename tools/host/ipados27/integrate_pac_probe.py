"""Create reviewable PAC integration copies, never edit the active CI checkout.

The root agent may copy the produced ci/ files after reviewing the diff.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def recount(patch):
    lines = patch.splitlines(keepends=True)
    for i, line in enumerate(lines):
        m = re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)', line)
        if not m:
            continue
        old = new = 0
        for item in lines[i+1:]:
            if item.startswith(('@@ ', '--- ', 'diff --git ')):
                break
            old += item.startswith((' ', '-'))
            new += item.startswith((' ', '+'))
        lines[i] = f'@@ -{m[1]},{old} +{m[2]},{new} @@{m[3]}\n'
    return ''.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT/'ci-worktree/ci')
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/ipados27-pac/integration')
    args = parser.parse_args()
    subprocess.run([sys.executable, str(ROOT/'tools/ipados27/make_pac_probe.py')], check=True)
    args.output.mkdir(parents=True, exist_ok=True)
    probe = (ROOT/'artifacts/ipados27-pac/X910PacProbe.inc').read_text()
    patch = (args.input/'x910-user-fault.patch').read_text()
    if 'X910PacProbe.inc' in patch:
        raise SystemExit('Input already contains PAC integration')
    # Based on xnu-10063.141.1 osfmk/arm64/sleh.c. The hook is narrowly guarded
    # by EL1, per-CPU active state, exception class and exact assembly PCs.
    hook = '''--- a/osfmk/arm64/sleh.c
+++ b/osfmk/arm64/sleh.c
@@ -633,6 +633,10 @@
 	ASSERT_CONTEXT_SANITY(context);
 
+	/* X910 opt-in PAC probe: recover only its own assembly instruction PCs. */
+	extern bool x910_pac_probe_recover(arm_saved_state_t *, uint32_t, uint64_t);
+	if (x910_pac_probe_recover(state, esr, far)) return;
+
 	task_vtimer_check(thread);
 
 #if CONFIG_DTRACE
 	/*
'''
    # Place before later SLEH hunks so git apply sees monotonically increasing
    # original line numbers for the same file.
    anchor = '--- a/osfmk/arm64/sleh.c\n+++ b/osfmk/arm64/sleh.c\n'
    assert patch.count(anchor) == 1
    patch = patch.replace(anchor, hook + anchor, 1)
    patch += '\n--- /dev/null\n+++ b/osfmk/arm64/X910PacProbe.inc\n@@ -0,0 +1,' + str(len(probe.splitlines())) + ' @@\n'
    patch += ''.join('+'+line+'\n' for line in probe.splitlines())
    # SLEH already includes fault instrumentation at its end. Keep this include
    # adjacent in the same hunk rather than relying on another patch stage.
    mark = '+#include "X910UserFault.inc"\n'
    if patch.count(mark) != 1:
        raise SystemExit('Pinned X910UserFault include context changed')
    # Preserve historical blank context lines in the manually maintained patch.
    # Only this existing hunk grows; the newly added hunks have exact lengths.
    before = patch.index(mark)
    header = patch.rfind('@@ ', 0, before)
    end = patch.index('\n', header)
    line = patch[header:end]
    match = re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+),(\d+) @@(.*)', line)
    if not match:
        raise SystemExit('Unexpected include hunk header')
    line = f'@@ -{match[1]},{match[2] or 1} +{match[3]},{int(match[4])+1} @@{match[5]}'
    patch = patch[:header]+line+patch[end:]
    patch = patch.replace(mark, mark+'+#include "X910PacProbe.inc"\n')
    (args.output/'x910-user-fault.patch').write_bytes(patch.encode())
    ui = (args.input/'X910UIExitProbe.inc').read_text()
    needle = 'static int x910_named_report_write('
    if ui.count(needle) != 1:
        raise SystemExit('Named report writer context changed')
    # The BSD and osfmk halves communicate through this one exported C symbol.
    pos = ui.index('int x910_gpu_report_file_write(')
    ui = ui[:pos]+'''int x910_pac_report_file_write(const char *,unsigned long);
int x910_pac_report_file_write(const char *text,unsigned long length) {
 return x910_named_report_write("/private/var/db/x910-pac.txt",text,length);
}
'''+ui[pos:]
    (args.output/'X910UIExitProbe.inc').write_bytes(ui.encode())
    userland = (args.input/'x910-userland-probe.patch').read_text()
    a = userland.index('--- /dev/null\n+++ b/bsd/kern/X910UIExitProbe.inc\n')
    b = userland.index('--- ', a+4)
    userland = userland[:a]+'--- /dev/null\n+++ b/bsd/kern/X910UIExitProbe.inc\n@@ -0,0 +1,'+str(len(ui.splitlines()))+' @@\n'+''.join('+'+line+'\n' for line in ui.splitlines())+userland[b:]
    (args.output/'x910-userland-probe.patch').write_bytes(recount(userland).encode())
    display = (args.input/'X910LegacyDisplayProbe.cpp').read_text()
    anchor = 'extern "C" void x910_display_after_data(void) {\n'
    assert display.count(anchor) == 1
    display = display.replace(anchor, '''extern "C" void x910_pac_probe_start(void);
'''+anchor+'''    // After root/Data setup; probe waits another 30 s before the CPU broadcast.
    unsigned x910_pac_mode=0;
    if(PE_parse_boot_argn("x910-test",&x910_pac_mode,sizeof(x910_pac_mode)) && (x910_pac_mode&1))x910_pac_probe_start();
''')
    (args.output/'X910LegacyDisplayProbe.cpp').write_bytes(display.encode())
    (args.output/'X910PacProbe.inc').write_bytes(probe.encode())
    print('PAC integration copies:', args.output)
    print('Gate: x910-test bit 0; report round 1500; EL0 and new-key values remain UNTESTED')


if __name__ == '__main__':
    main()
