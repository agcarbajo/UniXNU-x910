"""Retire only the obsolete pre-PMGR gate after checking its preserved copies."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-retire-esp'
FILES = {
    'kernel.macho': ('kernel-apfs-trustcache.macho', 'd19ebbd024a6fbfbdfe92c80462cfbaa39af74a0b21993af6540e2ebb0233dc2'),
    'kernel.macho.adt': ('kernel-apfs-trustcache.macho.adt', '12ab6f053a11900b864a9922f0e0866496266ed441d4ad533ab7900a5f13127e'),
    'kernel.macho.trustcache': ('kernel-apfs-trustcache.macho.trustcache', 'c9e50d678793ecaf8329ce022856c23c27775333181becb130c73ea93f376d17'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    preserved = ROOT/'artifacts/xnu-apfs-trustcache-gated'
    for name, (_, digest) in FILES.items():
        if sha((preserved/name).read_bytes()) != digest:
            raise RuntimeError('Preserved obsolete file differs: ' + name)
    old = ROOT/'config/x910-apfs-pmgr-el0.toml'
    new = ROOT/'config/x910-pmgr-pan-compact.toml'
    if 'kernel-apfs-trustcache.macho' in new.read_text():
        raise RuntimeError('Retired kernel still referenced')
    folder = ROOT/'artifacts/storage-esp'/datetime.now(timezone.utc).strftime('retire-pre-pmgr-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    (folder/'unixnu.before.toml').write_bytes(old.read_bytes())
    staged = '/tmp/x910-retire-menu'
    new_sha = remote.stage_gzip(new, staged, folder)
    lines = ['set -eu', 'test -n "$(getprop ro.twrp.version)"',
             'test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36',
             f'mkdir -p {MOUNT}', f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}',
             f"trap 'umount {MOUNT}' EXIT",
             f'test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d \' \' -f 1)" = {sha(old.read_bytes())}']
    for _, (name, digest) in FILES.items():
        lines.append(f'test "$(sha256sum {MOUNT}/EFI/UniXNU/X910/{name} | cut -d \' \' -f 1)" = {digest}')
    lines += [f'cp {staged} {MOUNT}/EFI/UniXNU/unixnu.toml',
              f'test "$(sha256sum {MOUNT}/EFI/UniXNU/unixnu.toml | cut -d \' \' -f 1)" = {new_sha}', 'sync']
    for _, (name, _) in FILES.items():
        lines.append(f'rm {MOUNT}/EFI/UniXNU/X910/{name}')
    lines += ['sync', f'stat -f -c "%a %S" {MOUNT}']
    space = remote.shell('\n'.join(lines)+'\n')
    record = dict(status='obsolete pre-PMGR gate retired; files preserved locally',
                  preserved_directory=str(preserved), files=FILES, menu_sha256=new_sha,
                  free_blocks_and_unit=space.strip(), boot_written=False, gpt_written=False)
    (folder/'record.json').write_text(json.dumps(record, indent=2)+'\n')
    print(str(folder/'record.json'), space)


if __name__ == '__main__':
    main()
