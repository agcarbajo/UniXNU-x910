"""Observe genuine XNU/APFS registration in QEMU; no guest state mutation."""
from pathlib import Path
import hashlib
import json
import shutil
import socket
import subprocess
import sys
import time
import argparse
from prepare_ramdisk_root_adt import decode
from make_x910_bootstrap_adt import node

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--candidate',type=Path,default=ROOT/'artifacts/xnu-apfs-amfi-candidate')
# QEMU is a VM: declaring it through /defaults/vmm-present is a true statement
# about this offline environment only; never used for the Samsung ADT.
parser.add_argument('--qemu-vmm-present',action='store_true')
parser.add_argument('--timeout',type=int,default=60)
args=parser.parse_args()
candidate=args.candidate
out=candidate/('qemu-exec-trace-vmm' if args.qemu_vmm_present else 'qemu-exec-trace');stage=out/'esp'
(stage/'EFI/BOOT').mkdir(parents=True,exist_ok=True)
payload=stage/'EFI/UniXNU';payload.mkdir(parents=True,exist_ok=True)
subprocess.run([sys.executable,ROOT/'sources/UniXNU/scripts/qemu-entry/make-dt.py',
                '--output',out/'qemu.adt','--armvirt','--platform-compatible','xiaomi,sheng',
                '--armcpu','--ramdisk','--nvram-proxy','--crypto-hash-method','sha2-384','--owned-memory-size','0x20000000','--amfi-platform-only',*(['--qemu-vmm-present'] if args.qemu_vmm_present else [])],check=True)
tree=decode((out/'qemu.adt').read_bytes())
def encode(item,parent=None):
    props,children=item;name=dict(props)['name'][:-1].decode()
    path='/' if parent is None else parent.rstrip('/')+'/'+name
    props=[(k,v) for k,v in props if k!='name']
    if path=='/chosen':
        props=[(k,v) for k,v in props if k not in ('dram-base','dram-size')]
        props += [('dram-base',bytes(8)),('dram-size',bytes(8)),('darwinboot-owned-dram',(1).to_bytes(8,'little'))]
    return node(name,props,[encode(c,path) for c in children])
(payload/'kernel.macho.adt').write_bytes(encode(tree))
for src,dst in [(ROOT/'artifacts/build/UniXNU.efi',stage/'EFI/BOOT/BOOTAA64.EFI'),
                (ROOT/'artifacts/darwinboot-owned/DarwinBootOwned.efi',payload/'DarwinBootOwned.efi'),
                (candidate/'kernel.macho',payload/'kernel.macho')]:shutil.copyfile(src,dst)
shutil.copyfile(ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/restore-apfs.img',payload/'restore-apfs.img')
(payload/'unixnu.toml').write_text('''version = 1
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
title = "QEMU actual XNU/APFS - NOT tablet qualification"
type = "xnu"
path = "kernel.macho"
initrd = "restore-apfs.img"
args = "-v debug=0x14e cpus=1 kt_fixed_zones=120 offline-apfs-load=1 rd=md0"
''')
names={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm-22','--defined-only',candidate/'kernel.macho'],text=True).splitlines() if len(p:=line.split())==3}
report=json.loads((candidate/'kernel.json').read_text())
with socket.socket() as reservation:
    reservation.bind(('127.0.0.1',0));port=reservation.getsockname()[1]
crypto_extents=[e for e in report['extents'] if e['module']=='com.apple.kec.corecrypto']
crypto_owner=' || '.join(f"(*(unsigned long long*){names['_g_crypto_funcs']:#x} >= {e['va']:#x} && *(unsigned long long*){names['_g_crypto_funcs']:#x} < {e['va']+e['size']:#x})" for e in crypto_extents)
commands=f'''set pagination off
set confirm off
set architecture aarch64
target remote :{port}
hbreak *{names['_panic']:#x}
commands
silent
printf "XNU_PANIC pc=%p format=%p\\n", $pc, $x0
x/s $x0
x/12gx $sp
x/s *(unsigned long long*)$sp
x/s *(unsigned long long*)($sp+16)
printf "PANIC_LR=%p FP=%p\\n", $x30, $x29
set $chain=$x29
set $depth=0
while $chain > 0xfffffff000000000 && $depth < 24
printf "FRAME %d %p\\n", $depth, *(unsigned long long*)($chain+8)
set $chain=*(unsigned long long*)$chain
set $depth=$depth+1
end
quit 2
end
hbreak *{report['module_entrypoints']['com.apple.kec.corecrypto']['start_va']:#x}
commands
silent
echo ORIGINAL_CORECRYPTO_KMOD_START\\n
continue
end
hbreak *0xfffffff00567ef2c
commands
silent
echo APFS_CTOR_1\\n
continue
end
hbreak *0xfffffff0056842e0
commands
silent
echo APFS_CTOR_2\\n
continue
end
hbreak *{report['module_entrypoints']['com.apple.filesystems.apfs']['start_va']:#x}
commands
silent
echo APFS_ORIGINAL_KMOD_START\\n
x/2gx 0xfffffff006b2d388
continue
end
hbreak *{names['_vfs_fsadd']:#x}
commands
silent
printf "VFS_FSADD vfe=%p return=%p\\n", $x0, $x30
x/10gx $x0
continue
end
hbreak *0xfffffff0076dfb64
commands
silent
printf "NAMEI_RETURN=%u\\n", $w0
continue
end
hbreak *0xfffffff0076dfc0c
commands
silent
printf "GETATTR_RETURN=%u\\n", $w0
continue
end
hbreak *0xfffffff0076dfc90
commands
silent
printf "MAC_CHECK_EXEC_RETURN=%u\\n", $w0
continue
end
hbreak *0xfffffff0076dfcb8
commands
silent
printf "AUTHORIZE_RETURN=%u\\n", $w0
continue
end
hbreak *0xfffffff0076dfd20
commands
silent
printf "READ_HEADER_RETURN=%u\\n", $w0
continue
end
hbreak *{names['_load_init_program_at_path']:#x}
commands
silent
printf "INIT_PATH=%p\\n", $x2
x/s $x2
continue
end
hbreak *0xfffffff0076e13dc
commands
silent
printf "INIT_PATH_RETURN errno=%u\\n", $w0
continue
end
hbreak *{names['_query_trust_cache']:#x}
commands
silent
printf "QUERY_TRUST_CACHE type=%u cdhash=", $w0
x/20bx $x1
continue
end
hbreak *{names['_exec_mach_imgact']:#x}
commands
silent
echo EXEC_MACH_IMGACT_ENTER\\n
continue
end
hbreak *0xfffffff0076e1268
commands
silent
echo PASS: INIT EXEC RETURNED SUCCESS\\n
quit 0
end
continue
'''
(out/'observe.gdb').write_text(commands)
with (out/'qemu.log').open('wb') as log:
    process=subprocess.Popen(['qemu-system-aarch64','-machine','virt,gic-version=3,virtualization=off,secure=off',
        '-cpu','max','-m','2048','-smp','1','-bios','/usr/share/AAVMF/AAVMF_CODE.fd',
        '-device','ramfb','-drive','format=raw,file=fat:rw:'+str(stage),'-nic','none',
        '-display','none','-serial','file:'+str(out/'serial.log'),'-monitor','none','-no-reboot',
        '-gdb',f'tcp:127.0.0.1:{port}','-S'],stdout=log,stderr=subprocess.STDOUT)
    try:
        time.sleep(0.5)
        if process.poll() is not None:raise SystemExit('QEMU failed to start: '+(out/'qemu.log').read_text())
        result=subprocess.run(['gdb-multiarch','-batch','-x',out/'observe.gdb'],capture_output=True,text=True,timeout=args.timeout)
        text=result.stdout+result.stderr
        (out/'gdb.log').write_text(text)
        observed=('XNU_PANIC' in text or 'PASS: INIT EXEC RETURNED SUCCESS' in text)
        (out/'result.json').write_text(json.dumps(dict(observation_completed=observed,exec_success=('PASS: INIT EXEC RETURNED SUCCESS' in text),kernel_sha256=hashlib.sha256((candidate/'kernel.macho').read_bytes()).hexdigest(),physical_tablet=False,apple_userland_executed=False,qemu_vmm_present_declared=args.qemu_vmm_present),indent=2)+'\n')
        print(text[-9000:])
        if not observed:raise SystemExit('No terminal exec observation')
    except subprocess.TimeoutExpired as error:
        text=b''.join(v if isinstance(v,bytes) else v.encode() for v in (error.stdout,error.stderr) if v)
        # Read-only snapshot of where the guest is after the bounded wait: a
        # second session only halts the guest and reads registers/stack.
        snapshot=f'''set pagination off
set architecture aarch64
target remote :{port}
printf "STALL pc=%p lr=%p sp=%p fp=%p cpsr=%x\\n", $pc, $x30, $sp, $x29, $cpsr
set $chain=$x29
set $depth=0
while $depth < 24
printf "STALL_FRAME %d %p\\n", $depth, *(unsigned long long*)($chain+8)
set $chain=*(unsigned long long*)$chain
set $depth=$depth+1
end
hbreak *{names['_sleh_synchronous']:#x}
set $hits=0
while $hits < 8
continue
printf "STALL_EXCEPTION esr=%x far=%p elr=%p\\n", $x1, $x2, *(unsigned long long*)($x0+0x108)
set $hits=$hits+1
end
'''
        (out/'stall.gdb').write_text(snapshot)
        try:
            stall=subprocess.run(['gdb-multiarch','-batch','-x',out/'stall.gdb'],capture_output=True,text=True,timeout=30)
            text+=(stall.stdout+stall.stderr).encode()
        except subprocess.TimeoutExpired:text+=b'STALL_SNAPSHOT_TIMEOUT\n'
        (out/'gdb.log').write_bytes(text)
        (out/'result.json').write_text(json.dumps(dict(observation_completed=False,timed_out=True,exec_success=False,kernel_sha256=hashlib.sha256((candidate/'kernel.macho').read_bytes()).hexdigest(),physical_tablet=False,apple_userland_executed=False,qemu_vmm_present_declared=args.qemu_vmm_present),indent=2)+'\n')
        raise SystemExit('Bounded XNU/APFS QEMU observation timed out')
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
