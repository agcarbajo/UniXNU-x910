"""Install the qualified standalone loader and ADT; reuse the corrected kernel."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib
import json
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
MOUNT='/tmp/x910-owned-esp'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    loader=ROOT/'artifacts/darwinboot-owned/DarwinBootOwned.efi'
    lm=json.loads(loader.with_name('manifest.json').read_text())
    if not (lm['qemu_tested'] and lm['qemu_owned_dram_matches_boot_args']
            and lm['darwin_enter_exact_machine_code_equal_to_v26'] and sha(loader)==lm['driver_sha256']):
        raise RuntimeError('Loader qualification missing')
    owned=ROOT/'artifacts/xnu-owned-dram'
    manifest=json.loads((owned/'manifest.json').read_text())
    adt=owned/'kernel.macho.adt';kernel=owned/'kernel.macho'
    if not (manifest['requires_loader_owned_dram'] and manifest['x910_panic_region_fixed']
            and not manifest['reset_probe_installed'] and sha(adt)==manifest['adt_sha256']
            and sha(kernel)==manifest['kernel_sha256']):
        raise RuntimeError('Owned ADT/kernel qualification missing')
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
    if remote.shell(guard).split()[0]!='4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22':raise RuntimeError('Expected v26 boot')
    if hashlib.sha256(remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip=2','count=2')).hexdigest()!='cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a':raise RuntimeError('GPT changed')
    folder=owned/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ');folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    try:
        old=remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old!=(ROOT/'config/x910-console-fixed.toml').read_bytes():raise RuntimeError('Previous menu changed')
        if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/kernel-source-fixed.macho').split()[0]!=sha(kernel):raise RuntimeError('Existing source kernel changed')
        for name in ('DarwinBootOwned.efi','kernel-source-owned.macho','kernel-source-owned.macho.adt'):
            remote.shell(f'set -eu\ntest ! -e {MOUNT}/EFI/UniXNU/X910/{name}\n')
    finally:remote.shell(f'umount {MOUNT}\n')
    config=ROOT/'config/x910-owned-dram.toml'
    files=[loader,adt,config]
    targets=['EFI/UniXNU/X910/DarwinBootOwned.efi','EFI/UniXNU/X910/kernel-source-owned.macho.adt','EFI/UniXNU/unixnu.toml']
    staged=[]
    for i,p in enumerate(files):
        ram=f'/tmp/x910-owned-{i}';dest=folder/str(i);dest.mkdir()
        staged.append((ram,remote.stage_gzip(p,ram,dest)))
    lines=['set -eu',f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}',f"trap 'umount {MOUNT}' EXIT",
           f'cp {MOUNT}/EFI/UniXNU/X910/kernel-source-fixed.macho {MOUNT}/EFI/UniXNU/X910/kernel-source-owned.macho',
           f'test "$(sha256sum {MOUNT}/EFI/UniXNU/X910/kernel-source-owned.macho | cut -d \' \' -f 1)" = {sha(kernel)}']
    for (ram,digest),target in zip(staged,targets):
        lines += [f'cp {ram} {MOUNT}/{target}',f'test "$(sha256sum {MOUNT}/{target} | cut -d \' \' -f 1)" = {digest}']
    lines.append('sync');remote.shell('\n'.join(lines)+'\n')
    record=dict(status='deployed and verified; not rebooted',loader_sha256=sha(loader),kernel_sha256=sha(kernel),adt_sha256=sha(adt),
                config_sha256=sha(config),boot_written=False,gpt_written=False,kernel_code_changed=False,
                runtime_owned_dram_binding=True,physical_tested=False,ipados_userland=False)
    (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(folder/'record.json')

if __name__=='__main__':main()
