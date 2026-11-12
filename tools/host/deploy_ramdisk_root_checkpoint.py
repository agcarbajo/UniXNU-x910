"""Install the reviewed RAM disk root selection checkpoint retaining the panic screen on the ESP through MSI/ADB."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import x910_remote_adb as remote
from inspect_xnu_candidate import inspect

ROOT=Path(__file__).resolve().parents[1]
MOUNT='/tmp/x910-ramdisk-root-esp'


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    candidate=ROOT/'artifacts/xnu-ramdisk-root-checkpoint'
    manifest=json.loads((candidate/'manifest.json').read_text())
    kernel=candidate/'kernel.macho';adt=candidate/'kernel.macho.adt'
    disk=candidate/'ramdisk-root-probe.img'
    if sha(disk.read_bytes())!=manifest.get('ramdisk_sha256') or disk.stat().st_size!=1048576 or manifest.get('root_device')!='md0' or manifest.get('filesystem') is not False or not manifest.get('stops_before_mount'):
        raise RuntimeError('Expected bounded non-filesystem RAM disk probe')
    config=ROOT/'config/x910-ramdisk-root-checkpoint.toml'
    if sha(kernel.read_bytes())!=manifest['kernel_sha256'] or sha(adt.read_bytes())!=manifest['adt_sha256']:
        raise RuntimeError('Candidate/ADT changed after qualification')
    inspect(kernel.read_bytes())
    if manifest['native_ufs'] or manifest['native_gpu'] or manifest['apple_userland'] or not manifest['reset_probe_installed'] or manifest['reset_delay_seconds']!=6 or manifest.get('reset_after')!='_IOFindBSDRoot' or manifest.get('reset_in')!='_bsd_init' or not manifest.get('requires_loader_owned_dram') or not manifest.get('panic_screen') or manifest.get('magenta_probe') is not False or not manifest.get('x910_panic_region_fixed') or manifest.get('reset_occurrence')!=1:
        raise RuntimeError('Only the reviewed CPU/platform candidate may be installed')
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
    folder=ROOT/'artifacts/xnu-ramdisk-root-checkpoint'/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    try:
        old=remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (folder/'unixnu.before.toml').write_bytes(old)
        if old!=(ROOT/'config/x910-bsd-services-checkpoint.toml').read_bytes():
            raise RuntimeError('The expected previous source-kernel menu changed')
        available,unit=map(int,remote.shell(f'stat -f -c "%a %S" {MOUNT}').split())
        if available*unit < kernel.stat().st_size+adt.stat().st_size+disk.stat().st_size+config.stat().st_size+1048576:
            raise RuntimeError('Insufficient ESP space for a new checkpoint')
        loader=ROOT/'artifacts/darwinboot-owned/DarwinBootOwned.efi'
        if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/DarwinBootOwned.efi').split()[0]!=sha(loader.read_bytes()):
            raise RuntimeError('Owned-DRAM loader changed')
        remote.shell(f'set -eu\ntest ! -e {MOUNT}/EFI/UniXNU/X910/kernel-ramdisk-root.macho\ntest ! -e {MOUNT}/EFI/UniXNU/X910/kernel-ramdisk-root.macho.adt\ntest ! -e {MOUNT}/EFI/UniXNU/X910/ramdisk-root-probe.img\n')
    finally:remote.shell(f'umount {MOUNT}\n')
    files=[kernel,adt,disk,config]
    targets=['EFI/UniXNU/X910/kernel-ramdisk-root.macho','EFI/UniXNU/X910/kernel-ramdisk-root.macho.adt','EFI/UniXNU/X910/ramdisk-root-probe.img','EFI/UniXNU/unixnu.toml']
    staged=[]
    for index,file in enumerate(files):
        target='/tmp/x910-ramdisk-root-'+str(index)
        staged.append((target,remote.stage_gzip(file,target,folder)))
    lines=['set -eu',f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}',f"trap 'umount {MOUNT}' EXIT"]
    for (source,digest),destination in zip(staged,targets):
        lines += [f'cp {source} {MOUNT}/{destination}',
                  f'test "$(sha256sum {MOUNT}/{destination} | cut -d \' \' -f 1)" = {digest}']
    lines.append('sync');remote.shell('\n'.join(lines)+'\n')
    record=dict(status='deployed; not rebooted',host=remote.HOST,serial=remote.SERIAL,
                hashes=dict(zip(targets,[x[1] for x in staged])),boot_written=False,gpt_written=False,
                source_kernel=True,ci_run=39499834282,ci_attempt=2,xnu_entry_observed=True,ipados_userland=False,post_mmu_reset_observed=True,platform_reset_observed=True,vm_reset_observed=True,console_reset_observed=False,kprintf_reset_observed=True,kalloc_fixed_reset_observed=True,vm_bootstrap_reset_observed=True,clock_bootstrap_reset_observed=True,thread_bootstrap_reset_observed=True,first_thread_reset_observed=True,scheduler_reset_observed=True,iokit_reset_observed=True,interrupts_reset_observed=True,startup_complete_reset_observed=True,pre_bsd_reset_observed=True,bsd_services_reset_observed=True,ramdisk_root_reset_observed=False,filesystem_mounted=False,panic_screen_retained=True,magenta_probe=False,reset_after='_IOFindBSDRoot',reset_in='_bsd_init',reset_delay_seconds=6)
    (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'record':str(folder/'record.json'),**record},indent=2))


if __name__=='__main__':main()
