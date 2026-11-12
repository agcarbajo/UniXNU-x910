"""Replace (or add) ONE file in the X910 ESP (sda36, FAT) from TWRP, with the same guards as update_ufs_root.py.

Usage: update_x910_esp_file.py <EFI/UniXNU/X910/name> <local file> --expect <sha256 of the installed file | absent>
                               --record <dir>
Refuses unless: TWRP with androidboot.em.model=SM-X910, the GPT array hash is the recorded one, the target lies
under EFI/UniXNU/X910/ and the installed file has exactly the expected hash (or is absent when --expect absent).
The file is staged in tablet RAM, hash-checked there, copied, read back and synced. Writes only that file in the ESP;
no other partition is opened for writing. Leaves a record.json with before/after hashes.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

import x910_remote_adb as remote

MOUNT = '/tmp/x910-esp-file'
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('source', type=Path)
    parser.add_argument('--expect', required=True)
    parser.add_argument('--record', type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'EFI/UniXNU/X910/[A-Za-z0-9._-]+', args.target):
        parser.error('target must be a plain file name under EFI/UniXNU/X910/')
    if args.expect != 'absent' and not re.fullmatch(r'[0-9a-f]{64}', args.expect):
        parser.error('--expect must be a sha256 or absent')
    data = args.source.read_bytes()
    new = hashlib.sha256(data).hexdigest()
    path = f'{MOUNT}/{args.target}'
    check = f'test ! -e {path}' if args.expect == 'absent' else f'test "$(sha256sum {path} | cut -d\' \' -f1)" = {args.expect}'
    ram = '/tmp/x910-esp-file-staged'
    # The kernel finds the WiFi container by scanning the raw ESP for the first 'WFW1' block (x910_esp_wfw_scan.py), so a
    # replaced container's old clusters would shadow the new file: zero every free cluster through the filesystem.
    zerofill = ''
    if args.target.endswith('wifi-fw.wfw'):
        zerofill = (f'dd if=/dev/zero of={MOUNT}/EFI/UniXNU/X910/.zerofill bs=1048576 2>/dev/null || true\nsync\n'
                    f'rm -f {MOUNT}/EFI/UniXNU/X910/.zerofill\nsync')
    subprocess.run(['adb', '-s', remote.SERIAL, 'push', str(args.source), ram], check=True, capture_output=True, timeout=900)
    out = remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(dd if=/dev/block/sda bs=4096 skip=2 count=2 2>/dev/null | sha256sum | cut -d' ' -f1)" = {GPT_ARRAY}
test "$(sha256sum {ram} | cut -d' ' -f1)" = {new}
mkdir -p {MOUNT}
mount -t vfat /dev/block/sda36 {MOUNT}
trap 'umount {MOUNT}' EXIT
{check}
cp {ram} {path}
sync
test "$(sha256sum {path} | cut -d' ' -f1)" = {new}
rm -f {ram}
{zerofill}
echo OK
''', timeout=900)
    if 'OK' not in out:
        raise SystemExit('ESP update did not confirm: ' + out[-400:])
    readback = remote.shell(f'''set -eu
mkdir -p {MOUNT}
mount -t vfat -o ro /dev/block/sda36 {MOUNT}
trap 'umount {MOUNT}' EXIT
sha256sum {path} | cut -d' ' -f1
''').strip().split()[-1]
    if readback != new:
        raise SystemExit('Independent read-only readback differs: ' + readback)
    args.record.mkdir(parents=True, exist_ok=True)
    record = dict(target=args.target, source=str(args.source), before_sha256=args.expect, after_sha256=new,
                  readback_sha256=readback, bytes=len(data), utc=datetime.now(timezone.utc).isoformat(),
                  status='replaced; read back from an independent read-only mount')
    (args.record/'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
