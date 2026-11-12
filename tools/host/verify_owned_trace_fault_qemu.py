"""Negative-only UDF fixture: qualify real EL1 fault registers and framebuffer."""
from pathlib import Path
import hashlib,json,re,socket,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1]
template=(ROOT/'tools/verify_launchd_prefix_qemu.py').read_text()
setup=template[:template.index('manifest = json.loads')].replace("out = candidate / 'qemu-screen'","out = candidate / 'qemu-owned-trace-fault'")
fixture=ROOT/'artifacts/darwinboot-owned-trace/negative-udf'
sys.argv=[__file__,'--candidate',str(ROOT/'artifacts/xnu-entry-mmu-sandbox'),'--no-vmm-present','--loader',str(fixture/'DarwinBootOwnedTrace.efi')]
exec(compile(setup,__file__,'exec'),globals())
m=json.loads((fixture/'manifest.json').read_text());assert m['injected_fault']
with (out/'qemu.log').open('wb') as log:
    process=subprocess.Popen(['qemu-system-aarch64','-machine','virt,gic-version=3,virtualization=off,secure=off','-cpu','max','-m','2048','-smp','1','-bios','/usr/share/AAVMF/AAVMF_CODE.fd','-device','ramfb','-drive','format=raw,file=fat:rw:'+str(stage),'-nic','none','-display','none','-serial','file:'+str(out/'serial.log'),'-monitor','none','-no-reboot','-gdb',f'tcp:127.0.0.1:{port}'],stdout=log,stderr=subprocess.STDOUT)
    try:
        deadline=time.monotonic()+45;match=None
        while time.monotonic()<deadline:
            serial=(out/'serial.log').read_text(errors='replace') if (out/'serial.log').exists() else ''
            match=re.search(r'X910 OWNED HANDOFF: pa=0x([0-9A-Fa-f]+) bytes=0x([0-9A-Fa-f]+)',serial)
            if match:break
            if process.poll() is not None:raise RuntimeError('QEMU exited before fixture')
            time.sleep(.2)
        assert match,'No actual trampoline address from loader'
        address=int(match[1],16);park=address+m['symbols']['trace_fault_park'];state=address+m['symbols']['trace_state']
        commands=f'''set pagination off
set confirm off
set architecture aarch64
target remote :{port}
hbreak *{park:#x}
commands
silent
set $x910_args=*(unsigned long long*){state:#x}
set $x910_fb=*(unsigned long long*)({state:#x}+8)
set $x910_row=*(unsigned long long*)($x910_args+0x38)
set $x910_h=*(unsigned long long*)($x910_args+0x48)
set $x910_mark=$x910_fb+($x910_h-1)*$x910_row
set $x910_esr=*(unsigned long long*)({state:#x}+32)
set $x910_sctlr=*(unsigned long long*)({state:#x}+64)
printf "FAULT esr=%lx elr=%lx sctlr=%lx phase=%lu\\n", $x910_esr,*(unsigned long long*)({state:#x}+40),$x910_sctlr,*(unsigned long long*)({state:#x}+24)
if ($x910_esr >> 26) != 0 || ($x910_sctlr & 0x1005) != 0 || *(unsigned long long*)({state:#x}+24) != 5
quit 3
end
if *(unsigned int*)$x910_mark != 0x58454c31 || *(unsigned int*)($x910_mark+4) != 0x4641554c
quit 4
end
python
import gdb
fb=int(gdb.parse_and_eval('$x910_fb'));n=int(gdb.parse_and_eval('$x910_row'))*int(gdb.parse_and_eval('$x910_h'))
gdb.execute('monitor pmemsave 0x%x 0x%x "{out/'framebuffer.bin'}"' % (fb,n))
end
echo PASS_REAL_EL1_FAULT_SCREEN\\n
quit 0
end
continue
'''
        (out/'observe.gdb').write_text(commands)
        result=subprocess.run(['gdb-multiarch','-batch','-x',out/'observe.gdb'],capture_output=True,text=True,timeout=50)
        text=result.stdout+result.stderr;(out/'gdb.log').write_text(text)
        passed=result.returncode==0 and 'PASS_REAL_EL1_FAULT_SCREEN' in text and (out/'framebuffer.bin').stat().st_size==800*600*4
        report=dict(passed=passed,negative_fixture_only=True,physical_tablet=False,loader_sha256=hashlib.sha256((fixture/'DarwinBootOwnedTrace.efi').read_bytes()).hexdigest(),trampoline_pa=hex(address),expected_phase=5)
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(text[-3000:]);print(json.dumps(report,indent=2))
        if not passed:raise SystemExit(1)
    finally:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait()
