"""Qualify actual marker stores and subsequent original EL0 SVC; no guest mutation."""
from pathlib import Path
import hashlib, json, socket, subprocess, sys, time
ROOT=Path(__file__).resolve().parents[1]
# Reuse the exact established synthetic DT/ESP preparation, not its observers.
template=(ROOT/'tools/verify_launchd_prefix_qemu.py').read_text()
setup=template[:template.index('manifest = json.loads')]
sys.argv=[__file__,'--candidate',str(ROOT/'artifacts/xnu-security-stages'),'--no-vmm-present']
exec(compile(setup,__file__,'exec'),globals())
m=json.loads((candidate/'manifest.json').read_text())
commands=f'''set pagination off
set confirm off
set architecture aarch64
target remote :{port}
'''
for label,stageinfo in m['stage_addresses'].items():
    commands+=f'''hbreak *{stageinfo['done']:#x}
commands
silent
set $x910_fb=*(unsigned long long*)({names['_vinfo']:#x}+16)
printf "STAGE_{label} fb=%p pixel=%x\\n", $x910_fb, *(unsigned int*)$x910_fb
if *(unsigned int*)$x910_fb != {stageinfo['color']:#x}
quit 6
end
dump binary memory {out/(label+'-pixels.bin')} $x910_fb ($x910_fb+262144)
'''
    if label=='policy': commands+='x/s *(unsigned long long*)$x0\n'
    commands+='continue\nend\n'
commands+=f'''hbreak *{names['_panic']:#x}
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
echo PASS_SECURITY_MARKERS_AND_EL0\\n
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
            passed=result.returncode==0 and 'PASS_SECURITY_MARKERS_AND_EL0' in text
        except subprocess.TimeoutExpired as e:
            text=str(e.stdout)+str(e.stderr);passed=False
        (out/'gdb.log').write_text(text)
        colors={}
        for label,info in m['stage_addresses'].items():
            path=out/(label+'-pixels.bin')
            colors[label]=path.exists() and path.read_bytes()==info['color'].to_bytes(4,'little')*65536
        report=dict(kernel_sha256=hashlib.sha256((candidate/'kernel.macho').read_bytes()).hexdigest(),passed=passed and all(colors.values()),colors=colors,no_vmm_present=True,physical_tablet=False,apple_userland_executed='ORIGINAL_EL0_SVC' in text)
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print(text[-5000:]);print(json.dumps(report,indent=2))
        if not report['passed']: raise SystemExit(1)
    finally:
        process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired: process.kill();process.wait()
