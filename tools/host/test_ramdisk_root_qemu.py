#!/usr/bin/env python3
"""Test v26 DarwinBoot logic with portable diagnostic output in QEMU.

The original Samsung debug library writes to a fixed physical framebuffer;
the portable build uses StdErr. Its DarwinEnter bytes are compared with v26.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
out = ROOT/'artifacts/ramdisk-root/qemu'
stage = out/'esp'
(stage/'EFI/BOOT').mkdir(parents=True, exist_ok=True)
(stage/'EFI/UniXNU').mkdir(parents=True, exist_ok=True)
driver = ROOT/'artifacts/darwinboot-owned/DarwinBootOwned.efi'
qualified = json.loads(driver.with_name('manifest.json').read_text())
if not qualified['darwin_enter_exact_machine_code_equal_to_v26'] or hashlib.sha256(driver.read_bytes()).hexdigest()!=qualified['driver_sha256']:
    raise SystemExit('Portable loader comparison/hash failed')
for src, dst in [(ROOT/'artifacts/build/UniXNU.efi',stage/'EFI/BOOT/BOOTAA64.EFI'),
                 (driver,stage/'EFI/UniXNU/DarwinBoot.efi'),
                 (ROOT/'artifacts/ramdisk-root/qemu-fixture/handoff-probe.macho',stage/'EFI/UniXNU/handoff-probe.macho'),
                 (ROOT/'artifacts/ramdisk-root/qemu-fixture/handoff-probe.macho.adt',stage/'EFI/UniXNU/handoff-probe.macho.adt')]:
    shutil.copyfile(src,dst)
(stage/'EFI/UniXNU/unixnu.toml').write_text('''version = 1
[boot]
timeout = 0
default = "handoff"
connect_all = true
[kits]
autoload = false
[[driver]]
path = "DarwinBoot.efi"
[[entry]]
id = "handoff"
title = "QEMU X910 handoff fixture - NOT XNU"
type = "xnu"
path = "handoff-probe.macho"
args = "x910-handoff-test=1"
''')
shutil.copyfile(ROOT/'artifacts/xnu-ramdisk-root-checkpoint/ramdisk-root-probe.img',stage/'EFI/UniXNU/ramdisk-root-probe.img')
config=stage/'EFI/UniXNU/unixnu.toml'
config.write_text(config.read_text().replace('path = "handoff-probe.macho"','path = "handoff-probe.macho"\ninitrd = "ramdisk-root-probe.img"'))
serial = out/'serial.log'
if serial.exists():
    serial.unlink()
with (out/'qemu.log').open('wb') as output:
    command = ['qemu-system-aarch64','-machine','virt,gic-version=3,virtualization=off',
               '-cpu','max','-m','2048','-smp','1','-bios','/usr/share/AAVMF/AAVMF_CODE.fd',
               '-device','ramfb','-device','qemu-xhci','-device','usb-kbd',
               '-drive','format=raw,file=fat:rw:'+str(stage),
               '-display','none','-serial','file:'+str(serial),'-monitor','none','-no-reboot',
               '-d','int,guest_errors',
               '-D',str(out/'qemu-trace.log')]
    process = subprocess.Popen(command,stdout=output,stderr=subprocess.STDOUT)
    try:
        start = time.monotonic()
        while time.monotonic()-start<150:
            text = serial.read_text(errors='replace') if serial.exists() else ''
            if 'PASS: ARCHITECTURAL COUNTER ADVANCES' in text and 'PASS: OWNED DRAM MATCHES BOOT_ARGS' in text and 'PASS: RAMDISK RANGE AND ALL CONTENT' in text:
                (out/'result.txt').write_text('PASS: RAMDisk range and all 1 MiB contents after ExitBootServices; owned DRAM and timer; synthetic fixture, NOT XNU\n')
                print((out/'result.txt').read_text())
                break
            if 'FAIL:' in text or 'Synchronous Exception' in text or process.poll() is not None:
                raise SystemExit('QEMU handoff failed; inspect '+str(serial))
            time.sleep(1)
        else:
            raise SystemExit('QEMU handoff timed out; inspect '+str(serial))
    finally:
        if process.poll() is None:
            process.terminate()
            try: process.wait(timeout=10)
            except subprocess.TimeoutExpired: process.kill(); process.wait()
