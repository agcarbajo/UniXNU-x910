#!/usr/bin/env python3
"""Verify final local artifacts, source pins and links without hardware access."""
import hashlib
import json
from pathlib import Path
import re
import struct
import tarfile

ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024*1024), b''): result.update(data)
    return result.hexdigest()

def main():
    uefi = ROOT/'artifacts/uefi'
    manifest = json.loads((uefi/'manifest.json').read_text())
    checked = []
    for line in (uefi/'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        assert sha(uefi/name) == expected, name
        assert manifest['sha256'][name] == expected, name
        checked.append(name)
    for path, expected in manifest['source_sha256'].items():
        assert sha(ROOT/path) == expected, path
    for name, expected in manifest['embedded_modules_sha256'].items():
        if name in ['UFSDxe','UsbMsdDxe']: continue
        path = ROOT/'artifacts/build'/(name+'.efi')
        assert sha(path) == expected, name
        data = path.read_bytes(); at = struct.unpack_from('<I',data,0x3c)[0]
        assert data[at:at+4] == b'PE\0\0', name
        assert struct.unpack_from('<H',data,at+4)[0] == 0xaa64, name
        assert struct.unpack_from('<H',data,at+24)[0] == 0x20b, name
    tar = uefi/next(n for n in manifest['sha256'] if n.endswith('-AP.tar'))
    with tarfile.open(tar) as archive:
        assert archive.getnames() == ['boot.img']
        result = hashlib.sha256(archive.extractfile('boot.img').read()).hexdigest()
        assert result == manifest['sha256'][tar.name.replace('-AP.tar','-boot.img')]
    esp = ROOT/'artifacts/esp'
    payload = json.loads((esp/'manifest.json').read_text())
    assert sha(esp/'X910-UFS-test-ESP-FAT32.img') == payload['image_sha256']
    for path, expected in payload['files'].items(): assert sha(esp/'files'/path) == expected
    assert sha(esp/'files/EFI/BOOT/BOOTAA64.EFI') == manifest['embedded_modules_sha256']['UniXNU']
    for doc in [ROOT/'README.md', *sorted((ROOT/'docs').glob('*.md'))]:
        for link in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf-8')):
            if '://' not in link and not link.startswith('#'):
                assert (doc.parent/link.split('#')[0]).exists(), (doc.name, link)
    report = {'status':'PASS','hardware':'NOT RUN', 'checked_images':checked,
              'verified':'SHA256, exported source hashes, AARCH64 PE images, Odin tar, FAT payload, documentation links',
              'boot_sha256':manifest['sha256'][next(n for n in checked if n.endswith('-boot.img'))]}
    (ROOT/'artifacts/validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__ == '__main__': main()
