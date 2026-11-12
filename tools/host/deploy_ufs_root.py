"""Install the NativeUfs (ipadosroot) kernel candidate on the ESP and make its media-report probe the default entry.

Retires three superseded test kernels (and their probe files) only after reading their hashes on the ESP and matching
exact local copies, then adds kernel-ufs-root.macho with its ADT and two-module trust cache and writes the menu last.
Boot, GPT, Android and Ubuntu are not written.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT/'artifacts/xnu-ufs-root'
MOUNT = '/tmp/x910-ufs-root-esp'
BOOT_V26 = '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22'
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'
RETIRE = {
    'kernel-apfs-load.macho': ('3a0015d9dc2a3a3d8674c38e9486cd5092e75dd6f8edbb3030486ee5e5aea5df', 'artifacts/xnu-apfs-load-checkpoint/kernel.macho'),
    'kernel-ramdisk-root.macho': ('089ff6f7facb1a2df34c7c321cb9f3f8df31e9bc669e6eaf459c9b2dc22dc7e6', 'artifacts/xnu-ramdisk-root-checkpoint/kernel.macho'),
    'kernel-apfs-mount.macho': ('d1b8ef16e7d15ef537ac7c2a959295e1d922d30d41660fa9f3a4985b23397c66', 'artifacts/xnu-apfs-mount-checkpoint/kernel.macho'),
    'kernel-apfs-mount.macho.adt': ('8fc857b003326a40cd62eea228f3bf7ba06fd7460371c8d9647f8b4b7d8c53ed', 'artifacts/ramdisk-root/qemu/esp/EFI/UniXNU/handoff-probe.macho.adt'),
    'ramdisk-root-probe.img': ('e86d75419a0b4bf2c9c748566790305e37e3c76b2f465bcd9a3ad8ccf8537818', 'artifacts/ramdisk-root/qemu/esp/EFI/UniXNU/ramdisk-root-probe.img'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    policy = json.loads((CANDIDATE/'kernel.policy.json').read_text())
    kernel = CANDIDATE/'kernel.macho'
    if sha(kernel.read_bytes()) != policy['kernel_sha256'] or policy['policy_count'] != 2:
        raise SystemExit('Candidate is not the filled two-policy kernel')
    if sha((CANDIDATE/'kernel.macho.trustcache').read_bytes()) != '7416ca4f8377146626bb284e2133c76bee6cb4e3ee0af5d648b186235a7323a7':
        raise SystemExit('Trust cache is not the original static+system bundle')
    if b'RAMDisk\0' in (CANDIDATE/'kernel.macho.adt').read_bytes():
        raise SystemExit('UFS root ADT must not carry a RAMDisk placeholder')
    for name, (digest, local) in RETIRE.items():
        if sha((ROOT/local).read_bytes()) != digest:
            raise SystemExit('Local preserved copy missing for ' + name)
    boot = remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 20
test "$(dd if=/dev/block/sda bs=4096 skip=2 count=2 2>/dev/null | sha256sum | cut -d' ' -f1)" = {GPT_ARRAY}
sha256sum /dev/block/by-name/boot
''').split()[0]
    if boot != BOOT_V26:
        raise SystemExit('Expected UEFI v26 boot')
    folder = CANDIDATE/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    config = ROOT/'config/x910-ufs-root.toml'
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/sda36 {MOUNT}\n')
    try:
        (folder/'unixnu.before.toml').write_bytes(remote.exec_out('cat', MOUNT+'/EFI/UniXNU/unixnu.toml'))
        for name, (digest, _) in RETIRE.items():
            if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/{name}').split()[0] != digest:
                raise SystemExit('ESP file differs from its preserved copy: ' + name)
    finally:
        remote.shell(f'umount {MOUNT}\n')
    files = [(kernel, 'EFI/UniXNU/X910/kernel-ufs-root.macho'),
             (CANDIDATE/'kernel.macho.adt', 'EFI/UniXNU/X910/kernel-ufs-root.macho.adt'),
             (CANDIDATE/'kernel.macho.trustcache', 'EFI/UniXNU/X910/kernel-ufs-root.macho.trustcache'),
             (config, 'EFI/UniXNU/unixnu.toml')]
    # Retire first (separately), so the large kernel fits; the menu still points at existing files meanwhile.
    lines = ['set -eu', f'mount -t vfat /dev/block/sda36 {MOUNT}', f"trap 'umount {MOUNT}' EXIT"]
    for name, (digest, _) in RETIRE.items():
        lines += [f'test "$(sha256sum {MOUNT}/EFI/UniXNU/X910/{name} | cut -d\' \' -f1)" = {digest}',
                  f'rm {MOUNT}/EFI/UniXNU/X910/{name}']
    lines.append('sync')
    remote.shell('\n'.join(lines) + '\n')
    lines = ['set -eu', f'mount -t vfat /dev/block/sda36 {MOUNT}', f"trap 'umount {MOUNT}' EXIT"]
    for index, (source, target) in enumerate(files):
        # adb push is binary-clean and fast enough for the 127 MB kernel; the tablet checks the hash before copying.
        ram = f'/tmp/x910-ufs-root-{index}'
        digest = sha(source.read_bytes())
        subprocess.run(['adb', '-s', remote.SERIAL, 'push', str(source), ram], check=True, capture_output=True, timeout=900)
        lines.append(f'test "$(sha256sum {ram} | cut -d\' \' -f1)" = {digest}')
        lines += [f'cp {ram} {MOUNT}/{target}', f'test "$(sha256sum {MOUNT}/{target} | cut -d\' \' -f1)" = {digest}',
                  f'rm -f {ram}']
    lines.append('sync')
    remote.shell('\n'.join(lines) + '\n', timeout=600)
    record = dict(status='deployed; not rebooted', serial=remote.SERIAL, kernel_sha256=policy['kernel_sha256'],
                  adt_sha256=sha((CANDIDATE/'kernel.macho.adt').read_bytes()),
                  trustcache_sha256='7416ca4f8377146626bb284e2133c76bee6cb4e3ee0af5d648b186235a7323a7',
                  config_sha256=sha(config.read_bytes()), retired={n: d for n, (d, _) in RETIRE.items()},
                  boot_written=False, gpt_written=False,
                  expected='panic screen "NATIVE_UFS media report" listing the published OS/SystemOS media, or a NATIVE_UFS reason')
    (folder/'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
