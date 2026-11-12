"""Select the existing, hash-checked typed-zone boot argument for the existing owned-DRAM kernel."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
MOUNT='/tmp/x910-recheck-esp'
sha=lambda b: hashlib.sha256(b).hexdigest()

def main():
    config=ROOT/'config/x910-typed-heap.toml'
    expected=(ROOT/'config/x910-owned-dram.toml').read_bytes()
    guard='''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
sha256sum /dev/block/by-name/boot
'''
    if remote.shell(guard).split()[0]!='4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22':
        raise RuntimeError('Expected v26 boot')
    if sha(remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip=2','count=2'))!='cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a':
        raise RuntimeError('GPT changed')
    folder=ROOT/'artifacts/xnu-owned-dram'/datetime.now(timezone.utc).strftime('typed-heap-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    checked={}
    try:
        old=remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old!=expected:raise RuntimeError('Unexpected previous menu')
        candidates={
            'DarwinBootOwned.efi': ROOT/'artifacts/darwinboot-owned/DarwinBootOwned.efi',
            'kernel-source-owned.macho': ROOT/'artifacts/xnu-owned-dram/kernel.macho',
            'kernel-source-owned.macho.adt': ROOT/'artifacts/xnu-owned-dram/kernel.macho.adt',
        }
        for name,local in candidates.items():
            path=f'{MOUNT}/EFI/UniXNU/X910/{name}'
            actual=remote.shell('sha256sum '+path).split()[0]
            if actual!=sha(local.read_bytes()):raise RuntimeError('Existing loader/kernel/ADT changed: '+name)
            checked[name]=actual
    finally:
        remote.shell(f'umount {MOUNT}\n')
    digest=remote.stage_gzip(config,'/tmp/x910-recheck-menu',folder)
    remote.shell(f'''set -eu
mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}
trap 'umount {MOUNT}' EXIT
cp /tmp/x910-recheck-menu {MOUNT}/EFI/UniXNU/unixnu.toml
test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d ' ' -f 1)" = {digest}
sync
''')
    record=dict(status='menu deployed and verified; not rebooted',config_sha256=digest,
                existing_candidates_verified=checked,kernel_written=False,boot_written=False,gpt_written=False,
                reason='Use supported kt_fixed_zones=120 as in UniXNU reference boards; retain allocator bounds assertions')
    (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(folder/'record.json')

if __name__=='__main__':main()
