"""Read the iPadOS 27 UFS log (read only) from TWRP and decode it into artifacts/ipados27-logs/<label>/.

Usage: x910_log27_pull.py <label>
Reads 8192 blocks of 4 KiB at LBA 233136128 of /dev/block/sda (ipadosroot + 64 GiB + 256 MiB, the log window) with dd into tablet
RAM, pulls it and runs UniXNU-sheng-ipados27/scripts/read-sheng-log.py --decode. Nothing on the tablet is written but /tmp.
"""
from pathlib import Path
import hashlib
import re
import shutil
import subprocess
import sys

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
READER = Path.home() / 'x910-build/27/UniXNU-sheng-ipados27/scripts/read-sheng-log.py'


def main():
    label = sys.argv[1]
    if not re.fullmatch(r'[a-z0-9-]+', label):
        raise SystemExit('label: lowercase letters, digits, hyphens')
    out = ROOT / 'artifacts/ipados27-logs' / label
    out.mkdir(parents=True, exist_ok=True)
    digest = remote.shell('set -eu; test -n "$(getprop ro.twrp.version)"; '
                          'dd if=/dev/block/sda bs=4096 skip=233136128 count=8192 of=/tmp/log27.bin 2>/dev/null; '
                          'sha256sum /tmp/log27.bin', timeout=300).split()[0]
    subprocess.run(['adb', '-s', remote.SERIAL, 'pull', '/tmp/log27.bin', str(out / 'log.bin')], check=True, capture_output=True)
    assert hashlib.sha256((out / 'log.bin').read_bytes()).hexdigest() == digest, 'pulled log differs'
    remote.shell('rm -f /tmp/log27.bin')
    r = subprocess.run([sys.executable, str(READER), '--decode', str(out / 'log.bin')], capture_output=True, text=True)
    print(r.stdout.strip(), r.stderr.strip()[-500:])
    decoded = Path(r.stdout.split(':', 1)[0].strip()) if r.stdout else None
    if decoded and decoded.is_dir():
        target = out / decoded.name
        shutil.rmtree(target, ignore_errors=True)
        # plain copy: shutil.copytree's copystat fails on the ntfs-3g (macFUSE) mount of DATA
        subprocess.run(['cp', '-R', str(decoded), str(target)], check=True)
        print('decoded into', target)


if __name__ == '__main__':
    main()
