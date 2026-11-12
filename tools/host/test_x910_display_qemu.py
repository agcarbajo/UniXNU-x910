"""Observe real display registration in XNU/QEMU; no tablet or drawing claim.

Hardware breakpoints only. Uses a synthetic DT and ramfb, and stops before
userland. Never changes guest registers, memory or return values.
"""
from pathlib import Path
import argparse,hashlib,json,shutil,socket,subprocess,sys,time
from prepare_ramdisk_root_adt import decode
from make_x910_bootstrap_adt import node
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('candidate',type=Path)
parser.add_argument('--stack-size',type=lambda s:int(s,0))
parser.add_argument('--display-observer',action='store_true');args=parser.parse_args()
candidate=args.candidate.resolve();out=candidate/'qemu-display';stage=out/'esp';payload=stage/'EFI/UniXNU'
(stage/'EFI/BOOT').mkdir(parents=True,exist_ok=True);payload.mkdir(parents=True,exist_ok=True)
subprocess.run([sys.executable,ROOT/'sources/UniXNU/scripts/qemu-entry/make-dt.py','--output',out/'qemu.adt',
    '--armvirt','--platform-compatible','xiaomi,sheng','--armcpu','--ramdisk','--trust-cache','--nvram-proxy',
    '--amfi-platform-only','--crypto-hash-method','sha2-384','--owned-memory-size','0x40000000'],check=True)
def encode(item,parent=None):
    props,children=item;name=dict(props)['name'][:-1].decode();path='/' if parent is None else parent.rstrip('/')+'/'+name
    props=[(k,v) for k,v in props if k!='name']
    if path=='/chosen':
        props=[(k,v) for k,v in props if k not in ('dram-base','dram-size')]
        props += [('dram-base',bytes(8)),('dram-size',bytes(8)),('darwinboot-owned-dram',(1).to_bytes(8,'little'))]
    return node(name,props,[encode(c,path) for c in children])
(payload/'kernel.macho.adt').write_bytes(encode(decode((out/'qemu.adt').read_bytes())))
for src,dst in [(ROOT/'artifacts/build/UniXNU.efi',stage/'EFI/BOOT/BOOTAA64.EFI'),
    (ROOT/'artifacts/darwinboot-ufs-dma/DarwinBootUfsDma.efi',payload/'DarwinBootUfsDma.efi'),
    (candidate/'kernel.macho',payload/'kernel.macho'),(candidate/'kernel.macho.trustcache',payload/'kernel.macho.trustcache'),
    (ROOT/'artifacts/xnu-apfs-aes-sandbox/restore-apfs.img',payload/'restore-apfs.img')]:shutil.copyfile(src,dst)
flags='offline-mobile-graphics-load=1 offline-legacy-register=1 offline-legacy-gop=1 offline-legacy-unit-scale=2 offline-legacy-pm=1 offline-legacy-validate=1 offline-legacy-transfer=1 offline-legacy-cpu-present=1 offline-legacy-phase=4 sheng-vsync=60'
(payload/'unixnu.toml').write_text('''version = 1
[boot]
timeout = 0
default = "display"
connect_all = true
[kits]
autoload = false
[[driver]]
path = "DarwinBootUfsDma.efi"
[[entry]]
id = "display"
title = "QEMU display registration only"
type = "xnu"
path = "kernel.macho"
initrd = "restore-apfs.img"
args = "-v debug=0x14e cpus=1 kt_fixed_zones=120 offline-apfs-load=1 rd=md0 sheng-pmgr=2 '''+flags+'"\n')
names={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm-22','--defined-only',candidate/'kernel.macho'],text=True).splitlines() if len(p:=line.split())==3}
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
checks={'stage':('_native_legacy_stage',10),'started':('_native_legacy_start_result',1),
    'registered':('_native_legacy_registration_calls',1),
    'parent':('_native_legacy_parent_match',1),'surface':('_native_legacy_surface_found',1),
    'dt_attached':('_native_legacy_dt_attached',1),'scale_status':('_native_legacy_unit_scale_status',0)}
commands=f'''set pagination off
set confirm off
set architecture aarch64
target remote :{port}
hbreak *{names['_panic']:#x}
commands
silent
printf "UNEXPECTED_PANIC format=%p LR=%p\\n", $x0,$x30
x/s $x0
quit 2
end
hbreak *{names['_native_legacy_display_checkpoint']:#x}
commands
silent
'''
for label,(sym,value) in checks.items():commands+=f'printf "DISPLAY_{label}=%u\\n", *(unsigned int*){names[sym]:#x}\n'
for sym in ('_native_legacy_gop_width','_native_legacy_gop_height','_native_legacy_meta_status','_native_legacy_surface_status'):
    commands+=f'printf "{sym}=%u\\n", *(unsigned int*){names[sym]:#x}\n'
condition=' && '.join(f'*(unsigned int*){names[sym]:#x}=={value}' for sym,value in checks.values())
if args.stack_size:
    commands+=f'printf "KERNEL_STACK_SIZE=%llu\\n", *(unsigned long long*){names["_kernel_stack_size"]:#x}\n'
    condition+=f' && *(unsigned long long*){names["_kernel_stack_size"]:#x}=={args.stack_size}'
if args.display_observer:
    snapshots=[n for n in names if 'x910_display_snapshot' in n]
    assert len(snapshots)==1,'Unique display snapshot function'
    observer=names['_x910_display_observer'];target=names[snapshots[0]]
    commands+=f'printf "DISPLAY_OBSERVER=%p\\n", *(unsigned long long*){observer:#x}\n'
    condition+=f' && *(unsigned long long*){observer:#x}=={target:#x}'
commands+=f'''if ({condition})
echo PASS: ORIGINAL FAMILY GOP DISPLAY REGISTERED\\n
quit 0
end
quit 3
end
continue
'''
(out/'observe.gdb').write_text(commands)
with (out/'qemu.log').open('wb') as log:
    q=subprocess.Popen(['qemu-system-aarch64','-machine','virt,gic-version=3,virtualization=off,secure=off','-cpu','max','-m','2048','-smp','1',
        '-bios','/usr/share/AAVMF/AAVMF_CODE.fd','-device','ramfb','-drive','format=raw,file=fat:rw:'+str(stage),'-nic','none',
        '-display','none','-serial','file:'+str(out/'serial.log'),'-monitor','none','-no-reboot','-gdb',f'tcp:127.0.0.1:{port}','-S'],stdout=log,stderr=subprocess.STDOUT)
    try:
        time.sleep(0.5)
        result=subprocess.run(['gdb-multiarch','-batch','-x',out/'observe.gdb'],capture_output=True,text=True,timeout=120)
        transcript=result.stdout+result.stderr;(out/'gdb.log').write_text(transcript)
        passed=result.returncode==0 and 'PASS: ORIGINAL FAMILY GOP DISPLAY REGISTERED' in transcript
        (out/'result.json').write_text(json.dumps(dict(passed=passed,kernel_sha256=hashlib.sha256((candidate/'kernel.macho').read_bytes()).hexdigest(),
            physical_tablet=False,springboard_tested=False,pixels_presented=False,
            validated_kernel_stack_bytes=args.stack_size if passed else None,
            display_observer_validated=args.display_observer and passed),indent=2)+'\n')
        print(transcript[-4000:])
        if not passed:raise SystemExit('QEMU registration did not pass')
    except subprocess.TimeoutExpired as error:
        (out/'gdb.log').write_bytes((error.stdout or b'')+(error.stderr or b''));raise SystemExit('QEMU registration timed out')
    finally:
        if q.poll() is None:
            q.terminate()
            try:q.wait(timeout=5)
            except subprocess.TimeoutExpired:q.kill();q.wait()
