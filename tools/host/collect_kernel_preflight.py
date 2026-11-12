"""Read the EFI preflight report through MSI, mounting only the ESP read-only."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import x910_remote_adb as remote
from x910_preflight_report import validate

ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-preflight-read'


def main():
    folder = ROOT/'artifacts/kernel-preflight'/datetime.now(timezone.utc).strftime('runtime-%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
mkdir -p {MOUNT}
mount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}
''')
    try:
        raw = remote.exec_out('cat', MOUNT+'/EFI/UniXNU/X910/kernel-preflight-v2.txt')
        (folder/'kernel-preflight-v2.txt').write_bytes(raw)
    finally:
        remote.shell(f'umount {MOUNT}\n')
    result = validate(raw.decode('ascii'))
    result['report_sha256'] = hashlib.sha256(raw).hexdigest()
    result['host'] = remote.HOST
    result['serial'] = remote.SERIAL
    (folder/'validated.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'directory': str(folder), **result}, indent=2))


if __name__ == '__main__':
    main()
