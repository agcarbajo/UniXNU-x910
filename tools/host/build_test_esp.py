#!/usr/bin/env python3
"""Build a local FAT32 UFS test payload; never opens a storage device."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

def run(*args): return subprocess.check_output([str(a) for a in args], stderr=subprocess.STDOUT, text=True)
def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''): digest.update(chunk)
    return digest.hexdigest()

def main():
    out = ROOT/'artifacts/esp'
    tree = out/'files'
    (tree/'EFI/BOOT').mkdir(parents=True, exist_ok=True)
    (tree/'EFI/UniXNU').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/'artifacts/build/UniXNU.efi', tree/'EFI/BOOT/BOOTAA64.EFI')
    shutil.copyfile(ROOT/'config/ufs-test-unixnu.toml', tree/'EFI/UniXNU/unixnu.toml')
    image = out/'X910-UFS-test-ESP-FAT32.img'
    with image.open('wb') as stream: stream.truncate(512*1024*1024)
    print(run('mkfs.fat', '--invariant', '-F', '32', '-S', '4096', '-s', '1', '-n', 'X910UFSTEST', image))
    for directory in ['::/EFI', '::/EFI/BOOT', '::/EFI/UniXNU']:
        run('mmd', '-i', image, directory)
    for source, target in [(tree/'EFI/BOOT/BOOTAA64.EFI', '::/EFI/BOOT/BOOTAA64.EFI'),
                           (tree/'EFI/UniXNU/unixnu.toml', '::/EFI/UniXNU/unixnu.toml')]:
        run('mcopy', '-i', image, source, target)
        with tempfile.TemporaryDirectory() as tmp:
            restored = Path(tmp)/source.name
            run('mcopy', '-i', image, target, restored)
            if sha(source) != sha(restored): raise RuntimeError('FAT file roundtrip mismatch')
    files = {str(p.relative_to(tree)): sha(p) for p in tree.rglob('*') if p.is_file()}
    manifest = {'status': 'offline test payload; not deployed', 'filesystem': 'FAT32',
                'logical_sector_bytes': 4096, 'image_bytes': image.stat().st_size,
                'image_sha256': sha(image), 'files': files,
                'contains_xnu_or_apple_userland': False}
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps(manifest, indent=2))

if __name__ == '__main__': main()
