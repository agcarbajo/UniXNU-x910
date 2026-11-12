"""Remove ONE file from the X910 ESP (sda36, FAT) from TWRP, with the guards of update_x910_esp_file.py.

Usage: remove_x910_esp_file.py <EFI/UniXNU/X910/name> --expect <sha256 of the installed file> --local <identical local copy>
                               --record <dir>
Refuses unless: TWRP with androidboot.em.model=SM-X910, the GPT array hash is the recorded one, the target lies under
EFI/UniXNU/X910/, the installed file has exactly the expected hash and the local copy has it too (nothing is removed
that is not kept locally). Removes only that file; no other partition is opened for writing. Leaves a record.json.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import x910_remote_adb as remote

MOUNT = '/tmp/x910-esp-file'
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('--expect', required=True)
    parser.add_argument('--local', type=Path, required=True)
    parser.add_argument('--record', type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'EFI/UniXNU/X910/[A-Za-z0-9._-]+', args.target):
        parser.error('target must be a plain file name under EFI/UniXNU/X910/')
    if not re.fullmatch(r'[0-9a-f]{64}', args.expect):
        parser.error('--expect must be a sha256')
    local = hashlib.sha256(args.local.read_bytes()).hexdigest()
    if local != args.expect:
        raise SystemExit(f'local copy {args.local} has {local}, not the expected hash: nothing removed')
    path = f'{MOUNT}/{args.target}'
    out = remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(dd if=/dev/block/sda bs=4096 skip=2 count=2 2>/dev/null | sha256sum | cut -d' ' -f1)" = {GPT_ARRAY}
mkdir -p {MOUNT}
mount -t vfat /dev/block/sda36 {MOUNT}
trap 'umount {MOUNT}' EXIT
test "$(sha256sum {path} | cut -d' ' -f1)" = {args.expect}
rm -f {path}
sync
test ! -e {path}
df -k {MOUNT} | tail -1
echo OK
''', timeout=600)
    if 'OK' not in out:
        raise SystemExit('ESP removal did not confirm: ' + out[-400:])
    check = remote.shell(f'''set -eu
mkdir -p {MOUNT}
mount -t vfat -o ro /dev/block/sda36 {MOUNT}
trap 'umount {MOUNT}' EXIT
test ! -e {path} && echo ABSENT
''').strip()
    if 'ABSENT' not in check:
        raise SystemExit('Independent read-only check still finds the file')
    args.record.mkdir(parents=True, exist_ok=True)
    record = dict(target=args.target, before_sha256=args.expect, local_copy=str(args.local), df=out.strip().splitlines()[-2],
                  utc=datetime.now(timezone.utc).isoformat(), status='removed; absent in an independent read-only mount')
    (args.record / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
