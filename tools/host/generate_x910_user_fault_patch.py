"""Generate/test a source-only X910 EL0 fault diagnostic from pinned sheng code.

Requires the locally verified C5 kern_exec patch chain. Does not touch Apple
firmware, device storage, or the owner's keys.
"""
import difflib
from pathlib import Path
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
work = ROOT/'artifacts/native-ram-block-diagnostic/c6-patch-chain'
work.mkdir(parents=True, exist_ok=True)
patches = ROOT/'artifacts/native-ram-block-diagnostic/c5-patch-chain/patches'
subprocess.run(['git', 'init', '-q', str(work)], check=True)
subprocess.run(['git', '-C', str(work), 'config', 'core.autocrlf', 'false'], check=True)
original = {'bsd/kern/kern_exec.c': (ROOT/'artifacts/native-ram-block-diagnostic/c5-patch-chain/bsd/kern/kern_exec.c').read_text()}
for name in ('bsd/kern/kern_exit.c', 'osfmk/arm64/sleh.c'):
    cache = ROOT/'artifacts/native-ram-block-diagnostic/xnu-exit-source'/Path(name).name
    if not cache.exists():
        url = 'https://raw.githubusercontent.com/apple-oss-distributions/xnu/d8b80295118ef25ac3a784134bcf95cd8e88109f/'+name
        cache.write_bytes(urllib.request.urlopen(url, timeout=30).read())
    out = work/name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(cache.read_bytes())
    for patch in sorted(patches.glob('*.patch')):
        if '+++ b/'+name in patch.read_text():
            subprocess.run(['git', 'apply', '--include='+name, str(patch)], cwd=work, check=True)
    original[name] = out.read_text()

pin = 'd92e7996b9d407a83b8db486b7f633c651d8683c'
probe = subprocess.check_output(['git', '-C', str(ROOT/'sources/UniXNU-sheng'), 'show', pin+':package/BootFaultProbe.c'], text=True)
probe = probe.split('// REASON-SCAN')[0]
a = probe.index('// No user memory access on the ordinary noncritical exit reporting path.')
b = probe.index('// Called on the ordinary exit path before coredump/sync')
probe = probe[:a]+probe[b:]
probe = probe.replace('boot_progress_', 'x910_fault_')
probe = '// Derived from sheng '+pin+' BootFaultProbe.c (MIT).\n'+probe
modified = dict(original)
modified['osfmk/arm64/sleh.c'] += '\n/* Observe EL0 faults without changing the original panic decisions. */\n#include "X910UserFault.inc"\n'
old = '\tproc_crash_coredump(p);'
assert modified['bsd/kern/kern_exit.c'].count(old) == 1
new = '''\t/* Collect the exiting task's observed breakpoint before coredump/sync. */
\tchar x910_exit_text[1200];
\textern void x910_fault_critical_exit(int, char *, unsigned long);
\tstrlcpy(x910_exit_text, prefix_str, sizeof(x910_exit_text));
\tx910_fault_critical_exit(proc_getpid(p), x910_exit_text, sizeof(x910_exit_text));
\tprefix_str = x910_exit_text;
'''+old
modified['bsd/kern/kern_exit.c'] = modified['bsd/kern/kern_exit.c'].replace(old, new)
for hook, args, signature in [('user_breakpoint', 'state, esr', 'void *, unsigned'), ('user_abort', 'state, esr, fault_addr', 'void *, unsigned, uint64_t')]:
    old = '\tboot_progress_'+hook+'('+args+');'
    assert modified['osfmk/arm64/sleh.c'].count(old) == 1
    new = old+'\n\textern void x910_fault_'+hook+'('+signature+');\n\tx910_fault_'+hook+'('+args+');'
    modified['osfmk/arm64/sleh.c'] = modified['osfmk/arm64/sleh.c'].replace(old, new)
modified['osfmk/arm64/X910UserFault.inc'] = probe.rstrip()+'\n'
patch_text = ''
for name, text in modified.items():
    patch_text += ''.join(difflib.unified_diff(original.get(name, '').splitlines(keepends=True), text.splitlines(keepends=True), fromfile='a/'+name if name in original else '/dev/null', tofile='b/'+name, n=3))
output = ROOT/'ci-worktree/ci/x910-user-fault.patch'
output.write_bytes(patch_text.encode())
# Check the complete late patch on the exact preceding sources.
generated = work/'osfmk/arm64/X910UserFault.inc'
if generated.exists():
    if generated.read_bytes() != modified['osfmk/arm64/X910UserFault.inc'].encode():
        raise SystemExit('Refuse to replace a modified generated diagnostic in the scratch test')
    generated.unlink()
for name, text in original.items():
    path = work/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(text.encode())
subprocess.run(['git', 'apply', '--check', str(output)], cwd=work, check=True)
print('PASS: late EL0 diagnostic patch applies over the pinned C5 source chain; sheng', pin)
