"""Remove ONE file from EFI/UniXNU/X910/ on the X910 ESP, only after proving a byte-identical local copy exists.

Usage: retire_x910_esp_file.py <EFI/UniXNU/X910/name> --local-copy <path> --record <dir>
Refuses unless: TWRP with androidboot.em.model=SM-X910, GPT array hash as recorded, the installed menu (unixnu.toml) does
not mention the file, and the installed file's sha256 equals the local copy's. Leaves a record with the hash and copy path.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import x910_remote_adb as remote

MOUNT = '/tmp/x910-esp-retire'
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('--local-copy', type=Path, required=True)
    parser.add_argument('--record', type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'EFI/UniXNU/X910/[A-Za-z0-9._-]+', args.target):
        parser.error('target must be a plain file name under EFI/UniXNU/X910/')
    name = args.target.rsplit('/', 1)[1]
    h = hashlib.sha256()
    with args.local_copy.open('rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            h.update(chunk)
    local = h.hexdigest()
    path = f'{MOUNT}/{args.target}'
    out = remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(dd if=/dev/block/sda bs=4096 skip=2 count=2 2>/dev/null | sha256sum | cut -d' ' -f1)" = {GPT_ARRAY}
mkdir -p {MOUNT}
mount -t vfat /dev/block/sda36 {MOUNT}
trap 'umount {MOUNT}' EXIT
if grep -q '{name}' {MOUNT}/EFI/UniXNU/unixnu.toml; then echo REFERENCED; exit 3; fi
test "$(sha256sum {path} | cut -d' ' -f1)" = {local}
rm {path}
sync
test ! -e {path}
df {MOUNT} | tail -1
echo OK
''', timeout=600)
    if 'OK' not in out:
        raise SystemExit('Retire did not confirm: ' + out[-400:])
    args.record.mkdir(parents=True, exist_ok=True)
    record = dict(target=args.target, sha256=local, local_copy=str(args.local_copy), utc=datetime.now(timezone.utc).isoformat(),
                  df=out.strip().splitlines()[-2], status='removed from ESP after hash match with the local copy; menu did not reference it')
    (args.record / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
