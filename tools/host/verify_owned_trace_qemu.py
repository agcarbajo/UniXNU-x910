"""Qualify actual marker stores and subsequent original EL0 SVC; no guest mutation."""
from pathlib import Path
import hashlib, json, socket, subprocess, sys, time
ROOT=Path(__file__).resolve().parents[1]
# Reuse the exact established synthetic DT/ESP preparation, not its observers.
template=(ROOT/'tools/verify_launchd_prefix_qemu.py').read_text()
setup=template[:template.index('manifest = json.loads')].replace("out = candidate / 'qemu-screen'","out = candidate / 'qemu-owned-trace'")
sys.argv=[__file__,'--candidate',str(ROOT/'artifacts/xnu-entry-mmu-sandbox'),'--no-vmm-present','--loader',str(ROOT/'artifacts/darwinboot-owned-trace/normal/DarwinBootOwnedTrace.efi')]
exec(compile(setup,__file__,'exec'),globals())
m=json.loads((candidate/'manifest.json').read_text())
commands=f'''set pagination off
set confirm off
set architecture aarch64
target remote :{port}
hbreak *{names['_arm_init']:#x}
commands
silent
python
import gdb
inf=gdb.selected_inferior()
args=int(gdb.parse_and_eval('$x0')) & ((1<<64)-1)
def q(off):return int.from_bytes(inf.read_memory(args+off,8),'little')
fb,row,height=q(0x28),q(0x38),q(0x48)
with open('{out}/video.json','w') as f: f.write(__import__('json').dumps(dict(base=fb,stride=row,height=height)))
band=(row*height//16)&~7
print('ARM_INIT_AFTER_MMU fb=%x band=%d args=%x' % (fb,band,args))
for label,n in [('entry',1),('mmu',2),('cache',3),('sctlr',4),('transition',5),('progress',0),('pre_tlbi',6)]:
    gdb.execute('monitor pmemsave 0x%x 0x%x "%s"' % (fb+band*n,band,'{out}/'+label+'-pixels.bin'))
end
continue
end
hbreak *{names['_panic']:#x}
commands
silent
echo XNU_PANIC\\n
x/s $x0
quit 2
end
hbreak *{names['_unix_syscall']:#x}
commands
silent
printf "ORIGINAL_EL0_SVC pc=%p cpsr=%x\\n", *(unsigned long long*)($x0+0x108), *(unsigned int*)($x0+0x110)
if (*(unsigned int*)($x0+0x110) & 31) != 0
quit 7
end
echo PASS_ENTRY_MMU_AND_EL0\\n
quit 0
end
continue
'''
(out/'observe.gdb').write_text(commands)
with (out/'qemu.log').open('wb') as log:
    process=subprocess.Popen(['qemu-system-aarch64','-machine','virt,gic-version=3,virtualization=off,secure=off','-cpu','max','-m','2048','-smp','1','-bios','/usr/share/AAVMF/AAVMF_CODE.fd','-device','ramfb','-drive','format=raw,file=fat:rw:'+str(stage),'-nic','none','-display','none','-serial','file:'+str(out/'serial.log'),'-monitor','none','-no-reboot','-gdb',f'tcp:127.0.0.1:{port}','-S'],stdout=log,stderr=subprocess.STDOUT)
    try:
        time.sleep(.5)
        try:
            result=subprocess.run(['gdb-multiarch','-batch','-x',out/'observe.gdb'],capture_output=True,text=True,timeout=100)
            text=result.stdout+result.stderr
            passed=result.returncode==0 and 'PASS_ENTRY_MMU_AND_EL0' in text
        except subprocess.TimeoutExpired as e:
            text=str(e.stdout)+str(e.stderr);passed=False
        (out/'gdb.log').write_text(text)
        colors={}
        video=json.loads((out/'video.json').read_text());row=video['stride']
        for label,color in [('entry',0xff0000ff),('mmu',0xffff00ff),('cache',0xffff8000),('sctlr',0xffff00ff),('transition',0xffff0000),('pre_tlbi',0xffffffff)]:
            path=out/(label+'-pixels.bin')
            pixels=path.read_bytes() if path.exists() else b''
            if label in ('entry','mmu'):
                colors[label]=len(pixels)>0 and len(pixels)%4==0 and pixels==color.to_bytes(4,'little')*(len(pixels)//4)
            else:
                colors[label]=len(pixels)>=row*16 and all(pixels[r*row:r*row+512]==color.to_bytes(4,'little')*128 for r in range(16))
        pixels=(out/'progress-pixels.bin').read_bytes()
        width=((row//32)&~7)*32
        colors['progress']=all(pixels[r*row:r*row+width]==(0xff00ffff).to_bytes(4,'little')*(width//4) and pixels[r*row+width:(r+1)*row]==(0xff00ff00).to_bytes(4,'little')*((row-width)//4) for r in range(16))
        report=dict(loader_sha256=hashlib.sha256((ROOT/'artifacts/darwinboot-owned-trace/normal/DarwinBootOwnedTrace.efi').read_bytes()).hexdigest(),kernel_sha256=hashlib.sha256((candidate/'kernel.macho').read_bytes()).hexdigest(),passed=passed and all(colors.values()),colors=colors,no_vmm_present=True,physical_tablet=False,apple_userland_executed='ORIGINAL_EL0_SVC' in text)
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print(text[-5000:]);print(json.dumps(report,indent=2))
        if not report['passed']: raise SystemExit(1)
    finally:
        process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired: process.kill();process.wait()
