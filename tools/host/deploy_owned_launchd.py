"""Swap only the kernel under the owned-RAM loader for the launchd-marker kernel.

Loader, ADT, trust cache, restore volume, boot and GPT stay as they are.
"""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import x910_remote_adb as remote
ROOT=Path(__file__).resolve().parents[1]
candidate=ROOT/'artifacts/xnu-launchd-prefix-owned'
sha=lambda b:hashlib.sha256(b).hexdigest()
kernel=candidate/'kernel.macho';config=ROOT/'config/x910-owned-launchd.toml'
manifest=json.loads((candidate/'manifest.json').read_text())
assert sha(kernel.read_bytes())==manifest['kernel_sha256']=='4a66681191bf675f16008d0bd4b02e987dfab8bf8a76b4f5c399c6dd0754acbc'
q=json.loads((candidate/'qemu-screen/result.json').read_text())
assert q['screen_qualified'] and q['apple_userland_executed'] and q['no_vmm_present'] and not q['panicked'] and q['kernel_sha256']==manifest['kernel_sha256']
assert 'X910 OWNED HANDOFF' in (candidate/'qemu-screen/serial.log').read_text()
loader=ROOT/'artifacts/darwinboot-owned-trace/normal/DarwinBootOwnedTrace.efi'
LOADER_SHA='1bde781c7c5c83e1ef243fd58308d0ce313ad4f1d58e76461fdf813b0b410178'
assert sha(loader.read_bytes())==LOADER_SHA
preserved=ROOT/'artifacts/xnu-entry-mmu-sandbox/kernel.macho'
PRESERVED_SHA='cf8d2b874aa94e3d61021c4179cc07140c8ed3b342339271a51c778b480c4aca'
assert sha(preserved.read_bytes())==PRESERVED_SHA
prior_config=ROOT/'config/x910-owned-trace.toml'
unchanged={'EFI/UniXNU/X910/kernel-pmgr-pan.macho.adt':sha((candidate/'kernel.macho.adt').read_bytes()),
 'EFI/UniXNU/X910/kernel-pmgr-pan.macho.trustcache':sha((candidate/'kernel.macho.trustcache').read_bytes()),
 'EFI/UniXNU/X910/DarwinBootOwnedTrace.efi':LOADER_SHA,
 'EFI/UniXNU/X910/restore-apfs.img':'aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05'}
mount='/tmp/x910-owned-launchd-esp'
pre=remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q androidboot.em.model=SM-X910 /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
test "$(blockdev --getsize64 /dev/block/sda36)" = 536870912
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
test "$(stat -f -c %T /tmp)" = tmpfs
sha256sum /dev/block/by-name/boot
''').split()[0]
assert pre=='4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22'
assert sha(remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip=2','count=2'))=='cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a'
folder=candidate/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ');folder.mkdir()
remote.shell(f'set -eu\nmkdir -p {mount}\nmount -t vfat -o ro /dev/block/sda36 {mount}\n')
try:
    old=remote.exec_out('cat',mount+'/EFI/UniXNU/unixnu.toml');(folder/'unixnu.before.toml').write_bytes(old)
    assert old==prior_config.read_bytes(),'menu changed since owned-trace deploy'
    assert remote.shell(f'sha256sum {mount}/EFI/UniXNU/X910/kernel-pmgr-pan.macho').split()[0]==PRESERVED_SHA
    for path,digest in unchanged.items():
        assert remote.shell(f'sha256sum {mount}/{path}').split()[0]==digest,path
finally:remote.shell(f'umount {mount}\n')
files=[(kernel,'/tmp/x910-owned-launchd-kernel','EFI/UniXNU/X910/kernel-pmgr-pan.macho'),(config,'/tmp/x910-owned-launchd.toml','EFI/UniXNU/unixnu.toml')]
staged=[(ram,target,remote.stage_gzip(file,ram,folder)) for file,ram,target in files]
lines=['set -eu',f'mount -t vfat /dev/block/sda36 {mount}',f"trap 'umount {mount}' EXIT"]
for ram,target,digest in staged:
    lines.extend([f'cp {ram} {mount}/{target}',f'test "$(sha256sum {mount}/{target} | cut -d \' \' -f 1)" = {digest}',f'rm -f {ram}'])
for path,digest in unchanged.items():lines.append(f'test "$(sha256sum {mount}/{path} | cut -d \' \' -f 1)" = {digest}')
lines.append('sync')
remote.shell('\n'.join(lines)+'\n')
record=dict(status='deployed; not rebooted',host=remote.HOST,serial=remote.SERIAL,kernel_sha256=manifest['kernel_sha256'],loader_sha256=LOADER_SHA,config_sha256=sha(config.read_bytes()),preserved_previous_kernel=str(preserved),boot_written=False,gpt_written=False,expected_screen='blue/magenta not drawn by this kernel; yellow top rows = load_init_program; X910 LAUNCHD screen = original launchd log prefix; panic screen if panic')
(folder/'record.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(dict(record=str(folder/'record.json'),**record),indent=2))
