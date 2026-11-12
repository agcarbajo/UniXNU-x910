"""Deploy the qualified loader fixture to the existing ESP through MSI/ADB.

Only the two test payload files and native menu config are written.
No boot image, GPT, Apple OS volume, Android or Ubuntu write. No reboot here.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-handoff-esp'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    payload = ROOT/'artifacts/handoff-probe/x910'
    manifest = json.loads((payload/'manifest.json').read_text())
    if manifest['qemu'] or manifest['kind']!='synthetic Mach-O handoff test, NOT XNU':
        raise RuntimeError('Only the X910 fixture can be installed')
    if 'PASS: DarwinBoot with portable diagnostics' not in (ROOT/'artifacts/handoff-probe/qemu/result.txt').read_text():
        raise RuntimeError('The QEMU integration must pass before deployment')
    files = [payload/'handoff-probe.macho',payload/'handoff-probe.macho.adt',ROOT/'config/x910-handoff-test.toml']
    if sha(files[0].read_bytes())!=manifest['macho_sha256'] or sha(files[1].read_bytes())!=manifest['adt_sha256']:
        raise RuntimeError('Payload hash mismatch')
    if struct.unpack_from('<4I',files[0].read_bytes())!=(0xfeedfacf,0x100000c,0,2):
        raise RuntimeError('Expected ARM64 Mach-O executable')
    boot = remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
test "$(stat -f -c %T /tmp)" = tmpfs
sha256sum /dev/block/by-name/boot
''').split()[0]
    if boot!='4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22':
        raise RuntimeError('Expected validated v26 boot')
    if sha(remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip=2','count=2'))!='cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a':
        raise RuntimeError('GPT identity changed')
    folder = ROOT/'artifacts/handoff-probe'/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    try:
        old = remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old!=(ROOT/'config/x910-kernel-preflight.toml').read_bytes():
            raise RuntimeError('Unexpected menu configuration')
        remote.shell(f'set -eu\ntest ! -e {MOUNT}/EFI/UniXNU/X910/handoff-probe.macho\ntest ! -e {MOUNT}/EFI/UniXNU/X910/handoff-probe.macho.adt\n')
        if remote.shell(f'sha256sum {MOUNT}/EFI/BOOT/BOOTAA64.EFI').split()[0]!='7030b1d9a0d984f89c288cecb3f52edb795ad1caaf458c0e93c560712f38d3d7':
            raise RuntimeError('ESP UniXNU changed')
    finally:
        remote.shell(f'umount {MOUNT}\n')
    staged = []
    for i,file in enumerate(files):
        target = '/tmp/x910-handoff-'+str(i)
        staged.append((target,remote.stage_gzip(file,target,folder)))
    destinations = ['EFI/UniXNU/X910/handoff-probe.macho',
                    'EFI/UniXNU/X910/handoff-probe.macho.adt','EFI/UniXNU/unixnu.toml']
    commands = [f'set -eu\nmount -t vfat /dev/block/by-name/unixnuesp {MOUNT}',f"trap 'umount {MOUNT}' EXIT"]
    for (source,digest),destination in zip(staged,destinations):
        commands += [f'cp {source} {MOUNT}/{destination}',
                     f'test "$(sha256sum {MOUNT}/{destination} | cut -d \' \' -f 1)" = {digest}']
    commands.append('sync')
    remote.shell('\n'.join(commands)+'\n')
    record = {'status':'deployed; not rebooted', 'host':remote.HOST,'serial':remote.SERIAL,
              'kind':manifest['kind'],'hashes':dict(zip(destinations,[s[1] for s in staged])),
              'boot_written':False,'gpt_written':False,'xnu_kernel_compiled':False,
              'tablet_handoff_passed':False,'qemu_portable_loader_passed':True}
    (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'record':str(folder/'record.json'),**record},indent=2))


if __name__ == '__main__':
    main()
