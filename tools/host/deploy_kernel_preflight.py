"""Install two files on the existing X910 ESP, relayed through MSI/ADB.

No partition, boot image or other volume is changed. Reboot is separate.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 on the Windows workstation.
    import tomli as tomllib

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
ESP = '/dev/block/by-name/unixnuesp'
MOUNT = '/tmp/x910-preflight-esp'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    app = ROOT/'artifacts/kernel-preflight/X910KernelPreflight.efi'
    config = ROOT/'config/x910-kernel-preflight.toml'
    data = app.read_bytes()
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    if (data[:2] != b'MZ' or data[pe:pe+4] != b'PE\0\0' or
        struct.unpack_from('<H', data, pe+4)[0] != 0xaa64 or
        struct.unpack_from('<H', data, pe+24)[0] != 0x20b or
        struct.unpack_from('<H', data, pe+24+68)[0] != 10):
        raise RuntimeError('Expected PE32+ AARCH64 UEFI application')
    parsed = tomllib.loads(config.read_text())
    assert parsed['boot']['default'] == 'preflight'
    assert parsed['entry'][0]['path'] == '/EFI/UniXNU/X910/X910KernelPreflight.efi'
    boot = remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
test "$(cat /sys/class/block/sda/sda36/size)" = 1048576
test "$(stat -f -c %T /tmp)" = tmpfs
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
sha256sum /dev/block/by-name/boot
''').strip()
    if boot.split()[0] != '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22':
        raise RuntimeError('The validated v26 UEFI must still be installed')
    print(boot)
    # Check exact installed GPT entries; no need to rewrite any metadata.
    entries = remote.exec_out('dd', 'if=/dev/block/sda', 'bs=4096', 'skip=2', 'count=2')
    if sha(entries) != 'cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a':
        raise RuntimeError('ESP GPT identity changed')
    folder = ROOT/'artifacts/kernel-preflight'/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro {ESP} {MOUNT}\n')
    try:
        old = remote.exec_out('cat', MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old not in ((ROOT/'config/ufs-test-unixnu.toml').read_bytes(), config.read_bytes()):
            raise RuntimeError('Unexpected previous configuration; review before replacing')
        remote.shell(f'set -eu\ntest ! -e {MOUNT}/EFI/UniXNU/X910/kernel-preflight-v2.txt\n')
        loader_hash = remote.shell(f'sha256sum {MOUNT}/EFI/BOOT/BOOTAA64.EFI').split()[0]
        if loader_hash != '7030b1d9a0d984f89c288cecb3f52edb795ad1caaf458c0e93c560712f38d3d7':
            raise RuntimeError('ESP loader changed')
    finally:
        remote.shell(f'umount {MOUNT}\n')
    app_hash = remote.stage_gzip(app, '/tmp/x910-preflight.efi', folder)
    config_hash = remote.stage_gzip(config, '/tmp/x910-preflight.toml', folder)
    # Publish the configuration last, after its referenced app is verified.
    script = f'''set -eu
mount -t vfat {ESP} {MOUNT}
trap 'umount {MOUNT}' EXIT
mkdir -p {MOUNT}/EFI/UniXNU/X910
cp /tmp/x910-preflight.efi {MOUNT}/EFI/UniXNU/X910/X910KernelPreflight.efi
test "$(sha256sum {MOUNT}/EFI/UniXNU/X910/X910KernelPreflight.efi | cut -d ' ' -f 1)" = {app_hash}
cp /tmp/x910-preflight.toml {MOUNT}/EFI/UniXNU/unixnu.toml
test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d ' ' -f 1)" = {config_hash}
sync
'''
    remote.shell(script)
    record = dict(status='deployed; not rebooted', host=remote.HOST, serial=remote.SERIAL,
                  app_sha256=app_hash, config_sha256=config_hash,
                  previous_config_sha256=sha(old), boot_written=False, gpt_written=False,
                  runtime_report_observed=False)
    (folder/'record.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps({'record': str(folder/'record.json'), **record}, indent=2))


if __name__ == '__main__':
    main()
