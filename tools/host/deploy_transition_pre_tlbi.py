"""Install an isolated diagnostic loader and select it; preserve kernel/boot/GPT."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import x910_remote_adb as remote
ROOT=Path(__file__).resolve().parents[1]
candidate=ROOT/'artifacts/xnu-entry-mmu-sandbox'
out=ROOT/'artifacts/darwinboot-transition-pre-tlbi'
sha=lambda b:hashlib.sha256(b).hexdigest()
loader=out/'DarwinBootPreTlbi.efi'
manifest=json.loads((out/'manifest.json').read_text())
q=json.loads((candidate/'qemu-loader-pre-tlbi/result.json').read_text())
assert sha(loader.read_bytes())==manifest['driver_sha256']==q['loader_sha256']
assert q['passed'] and q['apple_userland_executed'] and q['no_vmm_present'] and all(q['colors'].values())
assert q['kernel_sha256']=='cf8d2b874aa94e3d61021c4179cc07140c8ed3b342339271a51c778b480c4aca'
audit=json.loads((out/'transition-order-audit.json').read_text())
assert audit['passed'] and audit['loader_sha256']==manifest['driver_sha256'] and audit['barriers_preserved'] and audit['tlbi_count']==1 and audit['tlbi_word_index']<audit['sctlr_word_index']
assert manifest['tlbi_before_mmu_disable'] and not manifest['tlbi_removed']
oldfirst=json.loads((candidate/'qemu-pre-tlbi-old-first/result.json').read_text())
assert oldfirst['apple_userland_executed'] and oldfirst['no_vmm_present'] and not oldfirst['bounded_timeout'] and not oldfirst['panicked']
assert 'TC1/TC2 active, prior=1' in (candidate/'qemu-pre-tlbi-old-first/serial.log').read_text()
prior=json.loads((candidate/'deploy-20261025T184641Z/record.json').read_text())
trace_record=json.loads((ROOT/'artifacts/darwinboot-transition-progress/deploy-20261025T190441Z/record.json').read_text())
prior['hashes']['EFI/UniXNU/unixnu.toml']=trace_record['config_sha256']
config=ROOT/'config/x910-transition-pre-tlbi.toml'
assert config.read_text().count('DarwinBootPreTlbi.efi')==1
reference=ROOT/'artifacts/darwinboot-owned-restore-select/DarwinBootOwned.efi'
assert sha(reference.read_bytes())==manifest['reference_loader_sha256']
assert (out/'DarwinBoot.c').read_text().replace('means the loader transition code ran.','means the kernel entry code ran.').replace('Preparing XNU: cyan bar shows cache progress. Please wait.\\nA green bar across the top','Exiting boot services. A green bar across the top')==(reference.parent/'DarwinBoot.c').read_text()
folder=out/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ');folder.mkdir()
mount='/tmp/x910-transition-pre-tlbi-esp'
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
remote.shell(f'set -eu\nmkdir -p {mount}\nmount -t vfat -o ro /dev/block/sda36 {mount}\n')
try:
    for path,digest in prior['hashes'].items():
        assert remote.shell(f'sha256sum {mount}/{path}').split()[0]==digest,path
    assert remote.shell(f'sha256sum {mount}/EFI/UniXNU/X910/DarwinBootRestore.efi').split()[0]==manifest['reference_loader_sha256']
    assert remote.shell(f'sha256sum {mount}/EFI/UniXNU/X910/restore-apfs.img').split()[0]=='aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05'
    assert remote.shell(f'sha256sum {mount}/EFI/UniXNU/X910/DarwinBootProgress.efi').split()[0]==trace_record['loader_sha256']
    assert remote.shell(f'if test -e {mount}/EFI/UniXNU/X910/DarwinBootPreTlbi.efi; then echo EXISTS; else echo ABSENT; fi').strip()=='ABSENT'
    free,unit=map(int,remote.shell(f'stat -f -c "%a %S" {mount}').split());assert free*unit>loader.stat().st_size+config.stat().st_size+1048576
    (folder/'unixnu.before.toml').write_bytes(remote.exec_out('cat',mount+'/EFI/UniXNU/unixnu.toml'))
finally:remote.shell(f'umount {mount}\n')
files=[(loader,'/tmp/x910-transition-pre-tlbi.efi','EFI/UniXNU/X910/DarwinBootPreTlbi.efi'),(config,'/tmp/x910-transition-pre-tlbi.toml','EFI/UniXNU/unixnu.toml')]
staged=[(ram,target,remote.stage_gzip(file,ram,folder)) for file,ram,target in files]
lines=['set -eu',f'mount -t vfat /dev/block/sda36 {mount}',f"trap 'umount {mount}' EXIT"]
for ram,target,digest in staged:
    lines.extend([f'cp {ram} {mount}/{target}',f'test "$(sha256sum {mount}/{target} | cut -d \' \' -f 1)" = {digest}'])
for path,digest in prior['hashes'].items():
    if path!='EFI/UniXNU/unixnu.toml':lines.append(f'test "$(sha256sum {mount}/{path} | cut -d \' \' -f 1)" = {digest}')
lines.extend([f'test "$(sha256sum {mount}/EFI/UniXNU/X910/DarwinBootRestore.efi | cut -d \' \' -f 1)" = {manifest["reference_loader_sha256"]}','sync'])
remote.shell('\n'.join(lines)+'\n')
record=dict(status='deployed; not rebooted',host=remote.HOST,serial=remote.SERIAL,loader_sha256=manifest['driver_sha256'],config_sha256=sha(config.read_bytes()),kernel_sha256=q['kernel_sha256'],original_loader_preserved=True,boot_written=False,gpt_written=False,kernel_written=False,prior_record=str(candidate/'deploy-20261025T184641Z/record.json'))
(folder/'record.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(dict(record=str(folder/'record.json'),**record),indent=2))
