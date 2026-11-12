"""Observe the sheng-security candidate in QEMU: trust cache runtime, launchd
exec and code-signing. Read-only (hardware breakpoints, no guest mutation).

Breakpoints are keyed on symbol names so a rebuilt kernel needs no address edits.
QEMU resources are synthetic and never qualify Samsung hardware.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from prepare_ramdisk_root_adt import decode
from make_x910_bootstrap_adt import node

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--candidate', type=Path, default=ROOT / 'artifacts/xnu-ignition-screen-checkpoint')
parser.add_argument('--loader',type=Path,default=ROOT/'artifacts/darwinboot-owned-restore-select/DarwinBootOwned.efi')
parser.add_argument('--timeout', type=int, default=100)
# Drop the QEMU vmm-present declaration to approximate the hardware AMFI path.
parser.add_argument('--no-vmm-present', action='store_true')
parser.add_argument('--checkpoint', action='store_true', help='Observe the instrumented success gate and final reset request')
args = parser.parse_args()
candidate = args.candidate
out = candidate / 'qemu-screen'
stage = out / 'esp'
(stage / 'EFI/BOOT').mkdir(parents=True, exist_ok=True)
payload = stage / 'EFI/UniXNU'
payload.mkdir(parents=True, exist_ok=True)

subprocess.run([sys.executable, ROOT / 'sources/UniXNU/scripts/qemu-entry/make-dt.py',
                '--output', out / 'qemu.adt', '--armvirt', '--platform-compatible', 'xiaomi,sheng',
                '--armcpu', '--ramdisk', '--trust-cache', '--nvram-proxy',
                *([] if args.no_vmm_present else ['--qemu-vmm-present']),
                '--amfi-platform-only', '--crypto-hash-method', 'sha2-384', '--owned-memory-size', '0x20000000'], check=True)
tree = decode((out / 'qemu.adt').read_bytes())
def encode(item, parent=None):
    props, children = item
    name = dict(props)['name'][:-1].decode()
    path = '/' if parent is None else parent.rstrip('/') + '/' + name
    props = [(k, v) for k, v in props if k != 'name']
    if path == '/chosen':
        props = [(k, v) for k, v in props if k not in ('dram-base', 'dram-size')]
        props += [('dram-base', bytes(8)), ('dram-size', bytes(8)), ('darwinboot-owned-dram', (1).to_bytes(8, 'little'))]
    return node(name, props, [encode(c, path) for c in children])
(payload / 'kernel.macho.adt').write_bytes(encode(tree))

for src, dst in [(ROOT / 'artifacts/build/UniXNU.efi', stage / 'EFI/BOOT/BOOTAA64.EFI'),
                 (args.loader, payload / 'DarwinBootOwned.efi'),
                 (candidate / 'kernel.macho', payload / 'kernel.macho'),
                 (candidate / 'kernel.macho.trustcache', payload / 'kernel.macho.trustcache'),
                 (candidate / 'restore-apfs.img', payload / 'restore-apfs.img')]:
    shutil.copyfile(src, dst)
(payload / 'unixnu.toml').write_text('''version = 1
[boot]
timeout = 0
default = "apfs"
connect_all = true
[kits]
autoload = false
[[driver]]
path = "DarwinBootOwned.efi"
[[entry]]
id = "apfs"
title = "QEMU sheng-security XNU/APFS - NOT tablet qualification"
type = "xnu"
path = "kernel.macho"
initrd = "restore-apfs.img"
args = "-v debug=0x14e cpus=1 kt_fixed_zones=120 offline-apfs-load=1 rd=md0 sheng-pmgr=2''' + ''.join(' ' + a for a in os.environ.get('X910_EXTRA_BOOT_ARGS', '').split()) + '''"
''')

names = {p[2]: int(p[0], 16) for line in subprocess.check_output([os.environ.get('X910_LLVM_NM', 'llvm-nm-22'), '--defined-only', candidate / 'kernel.macho'], text=True).splitlines() if len(p := line.split()) == 3}
with socket.socket() as reservation:
    reservation.bind(('127.0.0.1', 0))
    port = reservation.getsockname()[1]


def probe(sym, label, extra_lines=()):
    body = f'hbreak *{names[sym]:#x}\ncommands\nsilent\necho {label}\\n\n'
    for line in extra_lines:
        body += line + '\n'
    return body + 'continue\nend\n'


manifest = json.loads((candidate / 'manifest.json').read_text())
trap_stop = manifest['gate_success_va'] if args.checkpoint else names['_mach_syscall']
commands = f'''set $x910_screen_seen=0
set $x910_mach_calls=0
set $x910_unix_calls=0
set pagination off
set confirm off
set architecture aarch64
target remote :{port}
hbreak *{names['_sleh_synchronous']:#x}
commands
silent
if (($x1 >> 26) == 0x25 && ($x1 & 0x3c) == 0x0c && (unsigned long long)$x2 < 0x0001000000000000 && (*(unsigned int*)($x0+0x110) & 0x400000) != 0)
printf "PAN_USER_PERMISSION_ABORT esr=%x far=%p saved_pc=%p saved_cpsr=%x\\n", $w1, $x2, *(unsigned long long*)($x0+0x108), *(unsigned int*)($x0+0x110)
quit 4
end
continue
end
hbreak *{manifest['marker_init_va']:#x}
commands
silent
x/8bx $x0
echo INIT_EXEC_EARLY_MARKER\\n
continue
end
hbreak *{manifest['gate_success_va']:#x}
commands
silent
echo ORIGINAL_LAUNCHD_PREFIX_MATCHED\\n
x/8bx $x0
set $x910_screen_seen=1
continue
end
hbreak *{manifest['screen_park_va']:#x}
commands
silent
set $x910_fb=*(unsigned long long*)({names['_vinfo']:#x}+16)
set $x910_h=*(unsigned int*){names['_vinfo']:#x}
set $x910_w=*(unsigned int*)({names['_vinfo']:#x}+4)
set $x910_rb=*(unsigned int*)({names['_vinfo']:#x}+12)
set $x910_mark=$x910_fb+($x910_h-1)*$x910_rb
printf "SCREEN_FRAMEBUFFER=%p WIDTH=%u HEIGHT=%u STRIDE=%u\\n", $x910_fb, $x910_w, $x910_h, $x910_rb
x/2wx $x910_mark
if ($x910_screen_seen == 1 && *(unsigned int*)$x910_mark == 0xc0ffee11 && *(unsigned int*)($x910_mark+4) == 0x5ceeda7a)
dump binary memory {out/'framebuffer.bin'} $x910_fb ($x910_fb+$x910_h*$x910_rb)
echo PASS: LAUNCHD PREFIX SCREEN_VERIFIED\\n
quit 0
end
quit 5
end
hbreak *{names['_panic']:#x}
commands
silent
printf "XNU_PANIC pc=%p\\n", $pc
x/s $x0
x/10gx $sp
x/s *(unsigned long long*)$sp
set $chain=$x29
set $depth=0
while $chain > 0xfffffff000000000 && $depth < 28
printf "FRAME %d %p\\n", $depth, *(unsigned long long*)($chain+8)
set $chain=*(unsigned long long*)$chain
set $depth=$depth+1
end
quit 2
end
hbreak *{names['_sheng_pmgr_checkpoint']:#x}
commands
silent
echo PMGR_CHECKPOINT\\n
x/16gx {names['_sheng_pmgr_observation']:#x}
continue
end
hbreak *{trap_stop:#x}
commands
silent
set $userpc=*(unsigned long long*)($x0+0x108)
set $saved_cpsr=*(unsigned int*)($x0+0x110)
set $x910_mach_calls=$x910_mach_calls+1
if $x910_mach_calls <= 16
printf "USER_MACH_SYSCALL n=%u pc=%p cpsr=%x code=%d\\n", $x910_mach_calls, $userpc, $saved_cpsr, *(int*)($x0+0x88)
end
if (*(unsigned int*)$x0 == 21 && ($saved_cpsr & 31) == 0 && $userpc > 0 && $userpc < 0x0001000000000000 && *(unsigned long long*){names['_sheng_pmgr_observation']:#x} == 5 && *(unsigned long long*)({names['_sheng_pmgr_observation']:#x}+8) == 0)
if $x910_mach_calls == 1
echo PASS: ORIGINAL INIT USERSPACE EXECUTED SVC FROM EL0 WITH PMGR PUBLISHED\\n
end
end
continue
end
hbreak *{names['_unix_syscall']:#x}
commands
silent
if (*(unsigned int*)($x0+0x88) == 4)
python
import gdb
try:
    x910_ss = int(gdb.parse_and_eval('$x0')) & ((1 << 64) - 1)
    x910_inf = gdb.selected_inferior()
    x910_fd = int.from_bytes(x910_inf.read_memory(x910_ss+8,8),'little')
    x910_buf = int.from_bytes(x910_inf.read_memory(x910_ss+16,8),'little')
    x910_len = int.from_bytes(x910_inf.read_memory(x910_ss+24,8),'little')
    print('USER_WRITE fd=%d len=%d bytes=%r' % (x910_fd,x910_len,bytes(x910_inf.read_memory(x910_buf,min(x910_len,4096)))))
except gdb.MemoryError:
    print('USER_WRITE unreadable pointer')
end
end
set $x910_unix_calls=$x910_unix_calls+1
if $x910_unix_calls <= 48
printf "USER_UNIX_SYSCALL n=%u pc=%p cpsr=%x code=%u\\n", $x910_unix_calls, *(unsigned long long*)($x0+0x108), *(unsigned int*)($x0+0x110), *(unsigned int*)($x0+0x88)
end
continue
end
{probe('_trust_cache_runtime_init', 'TRUST_CACHE_RUNTIME_INIT')}{probe('_load_static_trust_cache', 'LOAD_STATIC_TRUST_CACHE')}{probe('_query_trust_cache', 'QUERY_TRUST_CACHE', ['printf "  qtc type=%u cdhash=", $w0', 'x/20bx $x1'])}{probe('_vfs_mountroot', 'VFS_MOUNTROOT')}{probe('_load_init_program_at_path', 'INIT_PATH', ['x/s $x2'])}{probe('_exec_mach_imgact', 'EXEC_MACH_IMGACT_ENTER')}continue
'''
if args.checkpoint:
    marker = 'continue\n'
    at = commands.rfind(marker)
    commands = commands[:at] + f'''hbreak *{manifest['gate_smc_va']:#x}
commands
silent
printf "GATE_RESET_REQUEST w0=%x\\n", $w0
if ($el0_verified == 1 && $w0 == 0x84000009)
echo PASS: EL0 CONDITIONAL RESET REQUEST REACHED\\n
quit 0
end
quit 3
end
''' + commands[at:]
(out / 'observe.gdb').write_text(commands)

with (out / 'qemu.log').open('wb') as log:
    process = subprocess.Popen([os.environ.get('X910_QEMU', 'qemu-system-aarch64'), '-machine', 'virt,gic-version=3,virtualization=off,secure=off',
        '-cpu', 'max', '-m', '2048', '-smp', '1', '-bios', os.environ.get('X910_AAVMF', '/usr/share/AAVMF/AAVMF_CODE.fd'),
        '-device', 'ramfb', '-drive', 'format=raw,file=fat:rw:' + str(stage), '-nic', 'none',
        '-display', 'none', '-serial', 'file:' + str(out / 'serial.log'), '-monitor', 'none', '-no-reboot',
        '-gdb', f'tcp:127.0.0.1:{port}', '-S'], stdout=log, stderr=subprocess.STDOUT)
    try:
        time.sleep(0.5)
        if process.poll() is not None:
            raise SystemExit('QEMU failed to start: ' + (out / 'qemu.log').read_text())
        bounded = False
        try:
            result = subprocess.run([os.environ.get('X910_GDB', 'gdb-multiarch'), '-batch', '-x', out / 'observe.gdb'], capture_output=True, text=True, timeout=args.timeout)
            text = result.stdout + result.stderr
        except subprocess.TimeoutExpired as error:
            # No panic breakpoint fired within the window: the guest is still
            # running. Keep the milestones already printed and snapshot below.
            bounded = True
            def asstr(v):
                return v.decode(errors='replace') if isinstance(v, bytes) else (v or '')
            text = asstr(error.stdout) + asstr(error.stderr)
        panicked = 'XNU_PANIC' in text
        if not panicked and 'PAN_USER_PERMISSION_ABORT' not in text and 'SCREEN_VERIFIED' not in text:
            # Bounded run finished without a panic breakpoint: snapshot the guest.
            snap = f'''set pagination off
set architecture aarch64
target remote :{port}
printf "STALL pc=%p lr=%p fp=%p\\n", $pc, $x30, $x29
info registers x0 x1 x2 x3 x16 x19 cpsr
set $chain=$x29
set $depth=0
while $chain > 0xfffffff000000000 && $depth < 28
printf "STALL_FRAME %d %p\\n", $depth, *(unsigned long long*)($chain+8)
set $chain=*(unsigned long long*)$chain
set $depth=$depth+1
end
'''
            (out / 'stall.gdb').write_text(snap)
            try:
                s = subprocess.run([os.environ.get('X910_GDB', 'gdb-multiarch'), '-batch', '-x', out / 'stall.gdb'], capture_output=True, text=True, timeout=30)
                text += s.stdout + s.stderr
            except subprocess.TimeoutExpired:
                text += '\nSTALL_SNAPSHOT_TIMEOUT\n'
        (out / 'gdb.log').write_text(text)
        milestones = {k: (k in text) for k in ('TRUST_CACHE_RUNTIME_INIT', 'LOAD_STATIC_TRUST_CACHE', 'QUERY_TRUST_CACHE', 'VFS_MOUNTROOT', 'EXEC_MACH_IMGACT_ENTER')}
        (out / 'result.json').write_text(json.dumps(dict(
            kernel_sha256=hashlib.sha256((candidate / 'kernel.macho').read_bytes()).hexdigest(),
            panicked=panicked, bounded_timeout=bounded, observer_error=('Error in sourced command file' in text or 'Traceback (most recent call last)' in text), milestones=milestones, physical_tablet=False, apple_userland_executed=('PASS: ORIGINAL INIT USERSPACE EXECUTED SVC FROM EL0 WITH PMGR PUBLISHED' in text), no_vmm_present=args.no_vmm_present, sheng_pmgr_mode=2,
            unix_syscalls_observed=max([int(n) for n in re.findall(r'USER_UNIX_SYSCALL n=(\d+)',text)] or [0]), pan_permission_abort_observed=('PAN_USER_PERMISSION_ABORT' in text), screen_qualified=('PASS: LAUNCHD PREFIX SCREEN_VERIFIED' in text), reset_gate_qualified=('PASS: EL0 CONDITIONAL RESET REQUEST REACHED' in text)), indent=2) + '\n')
        print(text[-9000:])
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
