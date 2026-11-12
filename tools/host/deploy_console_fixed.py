"""Install the reviewed X910 console correction and continued source kernel on the ESP through MSI/ADB."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import x910_remote_adb as remote
from inspect_xnu_candidate import inspect

ROOT=Path(__file__).resolve().parents[1]
MOUNT='/tmp/x910-console-fixed-esp'


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    candidate=ROOT/'artifacts/xnu-console-fixed'
    manifest=json.loads((candidate/'manifest.json').read_text())
    kernel=candidate/'kernel.macho';adt=candidate/'kernel.macho.adt'
    config=ROOT/'config/x910-console-fixed.toml'
    if sha(kernel.read_bytes())!=manifest['kernel_sha256'] or sha(adt.read_bytes())!=manifest['adt_sha256']:
        raise RuntimeError('Candidate/ADT changed after qualification')
    inspect(kernel.read_bytes())
    if manifest['native_ufs'] or manifest['native_gpu'] or manifest['apple_userland'] or not manifest['reset_probe_installed'] or manifest['reset_delay_seconds']!=6 or manifest.get('reset_after')!='_PE_init_printf' or manifest.get('x910_panic_region_fixed') is not True or manifest.get('reset_occurrence')!=1:
        raise RuntimeError('Only the reviewed CPU/platform candidate may be installed')
    source_dir=ROOT/'artifacts/xnu-source-fixed'
    source_manifest=json.loads((source_dir/'manifest.json').read_text())
    source_kernel=source_dir/'kernel.macho'
    source_adt=source_dir/'kernel.macho.adt'
    if (not source_manifest.get('x910_panic_region_fixed') or source_manifest['reset_probe_installed']
            or sha(source_kernel.read_bytes())!=source_manifest['kernel_sha256']
            or sha(source_adt.read_bytes())!=source_manifest['adt_sha256']):
        raise RuntimeError('Continued source candidate does not match qualified correction')
    inspect(source_kernel.read_bytes())
    boot=remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
test "$(stat -f -c %T /tmp)" = tmpfs
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
sha256sum /dev/block/by-name/boot
''').split()[0]
    if boot!='4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22':
        raise RuntimeError('Expected validated v26 boot')
    if sha(remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip=2','count=2'))!='cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a':
        raise RuntimeError('GPT identity changed')
    folder=ROOT/'artifacts/xnu-console-fixed'/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    try:
        old=remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old!=(ROOT/'config/x910-console-before-checkpoint.toml').read_bytes():
            raise RuntimeError('The expected previous source-kernel menu changed')
        for name in ('kernel-console-fixed.macho','kernel-console-fixed.macho.adt',
                     'kernel-source-fixed.macho','kernel-source-fixed.macho.adt'):
            remote.shell(f'set -eu\ntest ! -e {MOUNT}/EFI/UniXNU/X910/{name}\n')
    finally:remote.shell(f'umount {MOUNT}\n')
    files=[kernel,adt,source_kernel,source_adt,config]
    targets=['EFI/UniXNU/X910/kernel-console-fixed.macho','EFI/UniXNU/X910/kernel-console-fixed.macho.adt','EFI/UniXNU/X910/kernel-source-fixed.macho','EFI/UniXNU/X910/kernel-source-fixed.macho.adt','EFI/UniXNU/unixnu.toml']
    staged=[]
    for index,file in enumerate(files):
        target='/tmp/x910-console-fixed-'+str(index)
        (folder/str(index)).mkdir()
        print('Staging '+str(index+1)+'/'+str(len(files))+': '+str(file),flush=True)
        staged.append((target,remote.stage_gzip(file,target,folder/str(index))))
    lines=['set -eu',f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}',f"trap 'umount {MOUNT}' EXIT"]
    for (source,digest),destination in zip(staged,targets):
        lines += [f'cp {source} {MOUNT}/{destination}',
                  f'test "$(sha256sum {MOUNT}/{destination} | cut -d \' \' -f 1)" = {digest}']
    lines.append('sync');remote.shell('\n'.join(lines)+'\n')
    record=dict(status='deployed; not rebooted',host=remote.HOST,serial=remote.SERIAL,
                hashes=dict(zip(targets,[x[1] for x in staged])),boot_written=False,gpt_written=False,
                source_kernel=True,ci_run=39499834282,ci_attempt=2,xnu_entry_observed=True,ipados_userland=False,post_mmu_reset_observed=True,platform_reset_observed=True,vm_reset_observed=True,console_reset_observed=False,kprintf_reset_observed=True,console_fixed_observed=False,x910_panic_region_fixed=True,reset_after='_PE_init_printf',reset_delay_seconds=6)
    (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'record':str(folder/'record.json'),**record},indent=2))


if __name__=='__main__':main()
