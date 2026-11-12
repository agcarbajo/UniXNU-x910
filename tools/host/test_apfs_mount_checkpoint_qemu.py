"""Observe genuine XNU/APFS registration in QEMU; no guest state mutation."""
from pathlib import Path
import hashlib
import json
import shutil
import socket
import subprocess
import sys
import time
from prepare_ramdisk_root_adt import decode
from make_x910_bootstrap_adt import node

ROOT=Path(__file__).resolve().parents[1]
candidate=ROOT/'artifacts/xnu-apfs-mount-checkpoint'
out=candidate/'qemu';stage=out/'esp'
(stage/'EFI/BOOT').mkdir(parents=True,exist_ok=True)
payload=stage/'EFI/UniXNU';payload.mkdir(parents=True,exist_ok=True)
subprocess.run([sys.executable,ROOT/'sources/UniXNU/scripts/qemu-entry/make-dt.py',
                '--output',out/'qemu.adt','--armvirt','--platform-compatible','xiaomi,sheng',
                '--armcpu','--ramdisk','--nvram-proxy','--crypto-hash-method','sha2-384','--owned-memory-size','0x20000000'],check=True)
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
hbreak *{json.loads((candidate/'manifest.json').read_text())['gate_success_va']:#x}
commands
silent
printf "VFS_MOUNTROOT_RESULT=%u\\n", $x0
printf "APFS_LOAD_STATUS=%u\\n", *(unsigned int*){names['_native_apfs_load_status']:#x}
printf "APFS_REGISTERED=%u\\n", *(unsigned int*){names['_native_apfs_registered']:#x}
printf "APFS_VFSOPS=%p\\n", *(unsigned long long*){names['_native_apfs_vfsops']:#x}
printf "VFSCONF=%p\\n", *(unsigned long long*){names['_vfsconf']:#x}
x/16gx *(unsigned long long*){names['_vfsconf']:#x}
set $v = *(unsigned long long*){names['_vfsconf']:#x}
set $found = 0
set $count = 0
while ($v != 0 && $count < 128)
if (*(unsigned int*)($v+8) == 0x73667061 && *(unsigned char*)($v+12) == 0)
set $found = 1
printf "ACTUAL_APFS_VFSTABLE=%p\\n", $v
end
set $v = *(unsigned long long*)($v+48)
set $count = $count+1
end
printf "ACTUAL_APFS_REGISTERED=%u\\n", $found
if ($x0 == 0 && $found == 1 && *(unsigned int*){names['_native_apfs_load_status']:#x} == 0 && *(unsigned int*){names['_prng_ready']:#x} == 1 && *(unsigned int*){names['_crypto_init']:#x} == 1 && ({crypto_owner}))
echo PASS: GENUINE APFS ROOT MOUNTED IN XNU\\n
echo PASS: ORIGINAL CRYPTO INITIALIZED AND TABLE OWNER VERIFIED\\n
quit 0
end
continue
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
        result=subprocess.run(['gdb-multiarch','-batch','-x',out/'observe.gdb'],capture_output=True,text=True,timeout=90)
        text=result.stdout+result.stderr
        (out/'gdb.log').write_text(text)
        passed=result.returncode==0 and 'PASS: GENUINE APFS ROOT MOUNTED IN XNU' in text and 'APFS_ORIGINAL_KMOD_START' in text and 'ORIGINAL_CORECRYPTO_KMOD_START' in text and 'PASS: ORIGINAL CRYPTO INITIALIZED' in text
        (out/'result.json').write_text(json.dumps(dict(passed=passed,kernel_sha256=hashlib.sha256((candidate/'kernel.macho').read_bytes()).hexdigest(),physical_tablet=False,filesystem_mounted=('PASS: GENUINE APFS ROOT MOUNTED' in text),apfs_vfs_registered=('ACTUAL_APFS_REGISTERED=1' in text)),indent=2)+'\n')
        print(text[-5000:])
        if not passed:raise SystemExit('Actual XNU/APFS QEMU test did not pass')
    except subprocess.TimeoutExpired as error:
        text=(error.stdout or b'')+(error.stderr or b'')
        (out/'gdb.log').write_bytes(text)
        raise SystemExit('Bounded XNU/APFS QEMU observation timed out')
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
