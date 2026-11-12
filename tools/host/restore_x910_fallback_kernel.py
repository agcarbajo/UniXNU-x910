"""Write a known candidate to the ESP as the menu's fallback kernel (kernel-stable.*), from TWRP, and verify each file by reading it back.

Usage: restore_x910_fallback_kernel.py
Copies are written beside the kernel, checked, and only then take the final names. Free space is checked first. Touches only the ESP's X910 folder.
The previous fallback's files are removed first because the ESP has no room for two.
"""
import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = '/tmp/x910-fallback/EFI/UniXNU/X910'
FILES = {'kernel-stable.macho': (ROOT/'artifacts/xnu-ufs-root-gpu-v4/kernel.macho', 'd57df7ea'),
         'kernel-stable.macho.adt': (ROOT/'artifacts/xnu-ufs-root-gpu-v4/kernel.macho.adt', '7fd9b6c6'),
         'kernel-stable.macho.gpuaddon': (ROOT/'artifacts/gpu-userland-v4/x910.gpuaddon', '9d3e779c'),
         'kernel-stable.macho.trustcache': (ROOT/'artifacts/gpu-userland-v4/owner-trust.bundle', '40aa0be4')}
OLD = [f'{prefix}{suffix}' for prefix in ('kernel-v1.macho', 'kernel-stable.macho') for suffix in ('', '.adt', '.gpuaddon', '.trustcache')]


def shell(command):
    return subprocess.run(['adb', 'shell', command], check=True, capture_output=True, text=True).stdout


digests = {}
for name, (path, expect) in FILES.items():
    digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digests[name].startswith(expect), name
shell('mkdir -p /tmp/x910-fallback; mount -t vfat /dev/block/sda36 /tmp/x910-fallback')
try:
    shell('rm -f ' + ' '.join(f'{DIR}/{name}' for name in OLD) + '; sync')
    free = int(shell('df -k /tmp/x910-fallback | tail -1').split()[3]) * 1024
    needed = sum(path.stat().st_size for path, _ in FILES.values())
    assert free > needed + (1 << 20), (free, needed)
    for name, (path, _) in FILES.items():
        subprocess.run(['adb', 'push', str(path), f'{DIR}/{name}.new'], check=True, capture_output=True)
        shell('sync')
        got = shell(f'sha256sum {DIR}/{name}.new').split()[0]
        assert got == digests[name], (name, got)
        shell(f'mv {DIR}/{name}.new {DIR}/{name}; sync')
    print(shell(f'sha256sum {DIR}/kernel-stable.*; df /tmp/x910-fallback | tail -1'))
finally:
    shell('umount /tmp/x910-fallback')
