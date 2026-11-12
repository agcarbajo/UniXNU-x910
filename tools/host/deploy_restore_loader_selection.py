"""Update only the exact ESP restore loader, after old-first QEMU qualification."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import x910_remote_adb as remote
ROOT=Path(__file__).resolve().parents[1]
C=ROOT/'artifacts/xnu-apfs-aes-restore-tc'
D=ROOT/'artifacts/darwinboot-owned-restore-select'
sha=lambda b:hashlib.sha256(b).hexdigest()
q=json.loads((C/'qemu-loader-old-first-fixed/result.json').read_text())
serial=(C/'qemu-loader-old-first-fixed/serial.log').read_text()
control=json.loads((C/'qemu-loader-old-first-control/result.json').read_text())
assert q['apple_userland_executed'] and q['no_vmm_present'] and not q['bounded_timeout'] and not q['panicked']
assert 'TC1/TC2 active, prior=1' in serial
assert not control['apple_userland_executed']
assert 'boot refused: Compromised Data' in (C/'qemu-loader-old-first-control/serial.log').read_text()
loader=D/'DarwinBootOwned.efi';manifest=json.loads((D/'manifest.json').read_text());assert sha(loader.read_bytes())==manifest['driver_sha256']
assert manifest['darwin_enter_exact_machine_code_equal_to_v26']
folder=D/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ');folder.mkdir()
mount='/tmp/x910-restore-loader-esp'
prior=json.loads((C/'deploy-20261025T131317Z/record.json').read_text())
remote.shell('set -eu\ntest -n "$(getprop ro.twrp.version)"\ngrep -q androidboot.em.model=SM-X910 /proc/cmdline\ntest "$(getprop ro.boot.bootloader)" = X910XXS5CYG1\ntest "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36\ntest "$(cat /sys/class/block/sda/sda36/start)" = 1729298432\ntest "$(blockdev --getsize64 /dev/block/sda36)" = 536870912\n')
remote.shell(f'set -eu\nmkdir -p {mount}\nmount -t vfat -o ro /dev/block/sda36 {mount}\n')
try:
 for path,digest in prior['hashes'].items():
  actual=remote.shell(f'sha256sum {mount}/{path}').split()[0]
  if actual!=digest:raise RuntimeError('Changed ESP preimage: '+path)
 old=(ROOT/'artifacts/darwinboot-owned-tcv1/DarwinBootOwned.efi')
 assert sha(old.read_bytes())==prior['hashes']['EFI/UniXNU/X910/DarwinBootRestore.efi']
finally:remote.shell(f'umount {mount}\n')
newsha=remote.stage_gzip(loader,'/tmp/x910-restore-select.efi',folder)
remote.shell(f'''set -eu
mount -t vfat /dev/block/sda36 {mount}
trap 'umount {mount}' EXIT
cp /tmp/x910-restore-select.efi {mount}/EFI/UniXNU/X910/DarwinBootRestore.efi
test "$(sha256sum {mount}/EFI/UniXNU/X910/DarwinBootRestore.efi | cut -d ' ' -f 1)" = {newsha}
sync
''')
r=dict(status='loader deployed, physical test pending',loader_sha256=newsha,kernel_sha256=q['kernel_sha256'],old_loader_sha256=sha(old.read_bytes()),preserved_old_loader=str(old),qemu_existing_loader_reproduced=True,qemu_existing_loader_fixed=True,boot_written=False,gpt_written=False,config_written=False,kernel_written=False,host=remote.HOST,serial=remote.SERIAL)
(folder/'record.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
