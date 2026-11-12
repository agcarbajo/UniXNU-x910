"""Retire old diagnostics from ESP only after verifying preserved local copies."""
from pathlib import Path
from datetime import datetime,timezone
import base64
import hashlib
import json
import re
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
MOUNT='/tmp/x910-compact-esp'
def sha(data):return hashlib.sha256(data).hexdigest()

def main():
    old=(ROOT/'config/x910-apfs-load-checkpoint.toml').read_bytes()
    compact=(ROOT/'config/x910-apfs-compact.toml').read_bytes()
    kept=set(re.findall(rb'(?:path|initrd) = "/EFI/UniXNU/X910/([^"/]+)"',compact))
    copies={}
    for folder in (ROOT/'artifacts').iterdir():
        if not folder.is_dir():continue
        for name in ('kernel.macho','kernel.macho.adt'):
            path=folder/name
            if path.is_file():copies[sha(path.read_bytes())]=path
    out=ROOT/'artifacts/storage-esp'/datetime.now(timezone.utc).strftime('compact-%Y%m%dT%H%M%SZ')
    out.mkdir()
    remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
mkdir -p {MOUNT}
mount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}
''')
    try:
        before=remote.exec_out('cat',MOUNT+'/EFI/UniXNU/unixnu.toml')
        (out/'unixnu.before.toml').write_bytes(before)
        if before!=old:raise RuntimeError('Expected APFS load menu changed')
        listing=remote.shell(f'for f in {MOUNT}/EFI/UniXNU/X910/kernel-*.macho*; do sha256sum "$f"; done\n')
        available,unit=map(int,remote.shell(f'stat -f -c "%a %S" {MOUNT}').split())
    finally:remote.shell(f'umount {MOUNT}\n')
    retire=[]
    for line in listing.splitlines():
        if not line.strip():continue
        digest,path=line.split();name=Path(path).name
        if not re.fullmatch(r'kernel-[a-z0-9-]+\.macho(?:\.adt)?',name):raise RuntimeError('Unexpected path')
        if name.encode() in kept:continue
        copy=copies.get(digest)
        if copy:retire.append(dict(name=name,sha256=digest,local=str(copy),bytes=copy.stat().st_size))
    needed=sum((ROOT/'artifacts/xnu-apfs-mount-checkpoint'/f).stat().st_size for f in ('kernel.macho','kernel.macho.adt','restore-apfs.img'))+2*1048576
    if available*unit+sum(f['bytes'] for f in retire)<needed:raise RuntimeError('Insufficient recoverable ESP space')
    lines=['set -eu',f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}',f"trap 'umount {MOUNT}' EXIT",
           f'test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d \' \' -f 1)" = {sha(old)}']
    for item in retire:
        lines.append(f'test "$(sha256sum {MOUNT}/EFI/UniXNU/X910/{item["name"]} | cut -d \' \' -f 1)" = {item["sha256"]}')
    lines += ["printf '%s' '"+base64.b64encode(compact).decode()+f"' | base64 -d > {MOUNT}/EFI/UniXNU/unixnu.toml.new",
              f'test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml.new | cut -d \' \' -f 1)" = {sha(compact)}',
              'sync',f'mv {MOUNT}/EFI/UniXNU/unixnu.toml.new {MOUNT}/EFI/UniXNU/unixnu.toml']
    for item in retire:lines.append(f'rm {MOUNT}/EFI/UniXNU/X910/{item["name"]}')
    lines += ['sync',f'stat -f -c "%a %S" {MOUNT}']
    script='\n'.join(lines)+'\n';(out/'compact.sh').write_text(script)
    result=remote.shell(script)
    (out/'record.json').write_text(json.dumps(dict(status='compacted; retained local copies verified',retired=retire,
         compact_menu_sha256=sha(compact),free_blocks_and_unit=result.strip(),boot_written=False,gpt_written=False),indent=2)+'\n')
    print(str(out/'record.json'));print(result)

if __name__=='__main__':main()
