"""Confirm in QEMU that the gated candidate reaches the reset gate (not a panic,
not the fallthrough) with the trust cache loaded. Read-only observation. QEMU
routes PSCI over HVC, so the terminal PSCI `smc` is the hardware reset request;
reaching it on the success path is the qualification. Hardware has real PSCI/SMC.
"""
from pathlib import Path
import hashlib
import json
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
candidate = ROOT / 'artifacts/xnu-apfs-trustcache-gated'
esp = candidate / 'qemu-exec-trace-novmm/esp'   # staged by observe_apfs_trustcache_exec_qemu --no-vmm-present
if not (esp / 'EFI/UniXNU/kernel.macho').exists():
    raise SystemExit('Stage the ESP first with observe_apfs_trustcache_exec_qemu.py --candidate artifacts/xnu-apfs-trustcache-gated --no-vmm-present')
out = candidate / 'qemu'
out.mkdir(parents=True, exist_ok=True)

SMC = 0xfffffff0073f9554          # PSCI SYSTEM_RESET smc on the gate success path
LOAD_INIT_PROGRAM = 0xfffffff0076e1084
PANIC = 0xfffffff0079a9268
TC_LOADED = 0xfffffff0071b4b79

with socket.socket() as r:
    r.bind(('127.0.0.1', 0))
    port = r.getsockname()[1]

gdb = f'''set pagination off
set confirm off
set architecture aarch64
target remote :{port}
hbreak *{SMC:#x}
commands
silent
printf "GATE_SMC_REACHED tc_loaded=%d\\n", *(unsigned char*){TC_LOADED:#x}
quit 0
end
hbreak *{LOAD_INIT_PROGRAM:#x}
commands
silent
echo FELL_THROUGH\\n
quit 3
end
hbreak *{PANIC:#x}
commands
silent
echo PANIC_BEFORE_GATE\\n
x/s $x0
quit 2
end
continue
'''
(out / 'verify.gdb').write_text(gdb)
log = (out / 'qemu.log').open('wb')
proc = subprocess.Popen(['qemu-system-aarch64', '-machine', 'virt,gic-version=3,virtualization=off,secure=off',
    '-cpu', 'max', '-m', '2048', '-smp', '1', '-bios', '/usr/share/AAVMF/AAVMF_CODE.fd',
    '-device', 'ramfb', '-drive', 'format=raw,file=fat:rw:' + str(esp), '-nic', 'none',
    '-display', 'none', '-serial', 'file:' + str(out / 'serial.log'), '-monitor', 'none', '-no-reboot',
    '-gdb', f'tcp:127.0.0.1:{port}', '-S'], stdout=log, stderr=subprocess.STDOUT)
try:
    time.sleep(0.5)
    res = subprocess.run(['gdb-multiarch', '-batch', '-x', out / 'verify.gdb'], capture_output=True, text=True, timeout=90)
    text = res.stdout + res.stderr
except subprocess.TimeoutExpired as e:
    text = (e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')) + ' TIMEOUT'
finally:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait()
(out / 'gdb.log').write_text(text)
gate = 'GATE_SMC_REACHED' in text
result = dict(
    kernel_sha256=hashlib.sha256((candidate / 'kernel.macho').read_bytes()).hexdigest(),
    gate_smc_reached=gate,
    fell_through='FELL_THROUGH' in text,
    panicked_before_gate='PANIC_BEFORE_GATE' in text,
    trust_cache_static_loaded=('tc_loaded=1' in text),
    psci_note='QEMU secure=off routes PSCI over HVC; smc here is the hardware reset request',
    physical_tablet=False, apple_userland_executed=False,
    passed=gate and 'FELL_THROUGH' not in text and 'PANIC_BEFORE_GATE' not in text and 'tc_loaded=1' in text)
(out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
if not result['passed']:
    raise SystemExit('Gate not qualified')
