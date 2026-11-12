"""Select the existing, hash-checked console checkpoint and continued source XNU boot."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
MOUNT='/tmp/x910-recheck-esp'
sha=lambda b: hashlib.sha256(b).hexdigest()

def main():
    config=ROOT/'config/x910-console-resume.toml'
    expected=(ROOT/'config/x910-kprintf-recheck.toml').read_bytes()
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
    folder=ROOT/'artifacts/xnu-console-checkpoint'/datetime.now(timezone.utc).strftime('recheck-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    checked={}
    try:
        old=remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old!=expected:raise RuntimeError('Unexpected previous menu')
        candidates={
            'kernel-console-reset.macho': ROOT/'artifacts/xnu-console-checkpoint/kernel.macho',
            'kernel-source.macho': ROOT/'artifacts/xnu-first-boot/kernel.macho',
            'kernel-kprintf-reset.macho': ROOT/'artifacts/xnu-kprintf-checkpoint/kernel.macho',
        }
        for name,local in candidates.items():
            for suffix in ('','.adt'):
                reference=Path(str(local)+suffix)
                path=f'{MOUNT}/EFI/UniXNU/X910/{name}{suffix}'
                actual=remote.shell('sha256sum '+path).split()[0]
                if actual!=sha(reference.read_bytes()):raise RuntimeError('Existing candidate changed: '+name+suffix)
                checked[name+suffix]=actual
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
                reason='Repeat console after full KPRINTF passed; offer existing source XNU without diagnostic reset')
    (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(folder/'record.json')

if __name__=='__main__':main()
