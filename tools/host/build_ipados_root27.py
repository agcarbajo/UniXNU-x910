"""Sign the iPadOS 27 (24A446) OS and SystemOS volumes with the owner key and verify them with the real C verifier.

Host only: nothing here talks to the tablet. Same VROOT01 scheme as the iOS 17 policies (artifacts/ipados-root,
tools/fill_x910_policy_carrier.py), produced by upstream's own signer (UniXNU kits/VerifiedRoot/tools/manifest.py,
imported unchanged) and checked by upstream's verify_image.py against a host build of kits/VerifiedRoot/src/verified_root.c:

    160-byte header "VROOT01\\0" (image bytes, block count, volume UUID, image SHA-256, table SHA-256, key SHA-256,
    generation) + 384-byte RSA3072-PKCS1v1.5-SHA256 signature = 544-byte signed header, then 32 bytes per 4 KiB block.

For iPadOS 27 the kernel carries only the 544-byte header (XNU_SOURCE_STORAGE_TABLES=userdata in
scripts/build-sheng-source-storage.py); the block table travels in the root image as the data object "<window>.vroot",
which NativeUfs reads and vr_open checks against the signed table digest. Outputs (artifacts/ipados-root27):

    policy-os/, policy-systemos/     upstream signer output (manifest.bin, header.bin, signature.bin, hashes.bin = .vroot
                                     object, trusted-key.bin, manifest.json) + verification.json
    policies/ipados-27.0.1-24A446/   --policy-dir for build-sheng-source-storage.py: OS/ and SystemOS/ with
                                     manifest.header.bin, trusted-key.bin, verification.json (no private material)

The private key is only read from artifacts/ipados-root/owner-keys; it is never copied.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path('/Users/agcar/x910-build/27/UniXNU-ipados27')
KIT = UPSTREAM/'kits/VerifiedRoot'
WORK = Path('/Users/agcar/x910-build/27/x910-root27')
OUT = ROOT/'artifacts/ipados-root27'
KEYS = ROOT/'artifacts/ipados-root/owner-keys'
INPUTS = Path('/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446')
BUILD = 'ipados-27.0.1-24A446'
OWNER_ANCHOR_SHA256 = 'dbae4972be0dea5484c4796678c93c15cb7346319ed31c3f085ebee5caa9605f'   # same anchor as iOS 17
VOLUMES = {
    # name: (file, bytes, sha256, APFS volume UUID of the root volume; profile.toml [root] of upstream 24A446)
    'OS': ('043-68950-668.dmg', 9613344768, '8a12cdad43f8f0d33dadcf01a800a560222baf40c05f71374c460ba57ba3a739',
           '2F8E6EED-68D5-4261-B8A3-12571BAA2DD4'),
    'SystemOS': ('043-69086-713.dmg', 6016729088, 'd5b4873d35c85f96eaafaa31c59602b485afe33b5067eff1af67ba31204cdb4a',
                 'F914C62A-AD00-47C6-8281-5746291C339A'),
}


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class Scan:
    """Pass-through stream that records the APFS volume superblocks (APSB) it sees in 4 KiB reads."""
    def __init__(self, handle):
        self.handle, self.index, self.volumes = handle, 0, {}

    def read(self, n):
        data = self.handle.read(n)
        if len(data) == 4096 and data[32:36] == b'APSB':
            vol = str(uuid.UUID(bytes=data[0xF0:0x100])).upper()
            name = data[0x2C0:0x2C0 + 256].split(b'\0', 1)[0].decode(errors='replace')
            self.volumes.setdefault(vol, dict(name=name, first_block=self.index))
        self.index += 1
        return data


def library():
    WORK.mkdir(parents=True, exist_ok=True)
    out = WORK/'verified-root-host.dylib'
    subprocess.run(['xcrun', 'clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-dynamiclib',
                    '-I', str(KIT/'include'), '-I', '/opt/local/include', str(KIT/'src/verified_root.c'),
                    str(KIT/'tests/openssl_provider.c'), '-L', '/opt/local/lib', '-lcrypto', '-o', str(out)], check=True)
    return out


def sign(name, signer):
    file, size, digest, volume = VOLUMES[name]
    image = INPUTS/file
    if image.stat().st_size != size:
        raise SystemExit(f'{image}: not the verified {size}-byte {name} volume')
    folder = WORK/f'policy-{name.lower()}'
    if folder.exists():
        shutil.rmtree(folder)
    with image.open('rb', buffering=16 << 20) as handle:
        scan = Scan(handle)
        record = signer.make(scan, size, KEYS/'owner.pem', KEYS/'owner-public.pem', uuid.UUID(volume), 1, folder)
    if record['image_sha256'] != digest:
        raise SystemExit(f'{name}: image SHA-256 {record["image_sha256"]} is not the pinned {digest}')
    if volume not in scan.volumes:
        raise SystemExit(f'{name}: APFS volume {volume} not found in the image ({sorted(scan.volumes)})')
    if record['trusted_key_sha256'] != OWNER_ANCHOR_SHA256:
        raise SystemExit('Owner anchor differs from the iOS 17 owner anchor')
    record['apfs_volumes_seen'] = scan.volumes
    (folder/'manifest.json').write_text(json.dumps(record, indent=2) + '\n')
    return folder, record


def verify(name, folder, dylib):
    file, _, _, volume = VOLUMES[name]
    subprocess.run(['python3', '-I', str(KIT/'tools/verify_image.py'), '--library', str(dylib),
                    '--manifest', str(folder/'manifest.bin'), '--trusted-key', str(folder/'trusted-key.bin'),
                    '--image', str(INPUTS/file), '--volume-uuid', volume, '--minimum-generation', '1',
                    '--output', str(folder/'verification.json')], check=True)
    # Header-only path (what the 27 kernel carries) + .vroot object = the full envelope vr_open authenticates.
    data = (folder/'manifest.bin').read_bytes()
    header, table = data[:544], (folder/'hashes.bin').read_bytes()
    if header != (folder/'header.bin').read_bytes() + (folder/'signature.bin').read_bytes() or data[544:] != table:
        raise SystemExit(f'{name}: manifest.bin is not header + signature + hashes.bin')
    if hashlib.sha256(table).digest() != header[88:120]:
        raise SystemExit(f'{name}: .vroot table digest differs from the signed header')

    class View(ctypes.Structure):
        _fields_ = [('hashes', ctypes.c_void_p), ('image_bytes', ctypes.c_uint64), ('block_count', ctypes.c_uint64),
                    ('generation', ctypes.c_uint64), ('volume_uuid', ctypes.c_uint8 * 16), ('image_sha256', ctypes.c_uint8 * 32)]
    native = ctypes.CDLL(str(dylib))
    native.vr_host_open_header.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(View)]
    view = View()
    key = (folder/'trusted-key.bin').read_bytes()
    if native.vr_host_open_header(ctypes.create_string_buffer(header), 544, ctypes.create_string_buffer(key), 1, ctypes.byref(view)):
        raise SystemExit(f'{name}: header-only policy rejected by vr_open_header')
    (folder/'manifest.header.bin').write_bytes(header)
    report = json.loads((folder/'verification.json').read_text())
    report['header_only_vr_open_header'] = True
    (folder/'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def publish(name, folder):
    target = OUT/f'policy-{name.lower()}'
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(folder, target)
    policy = OUT/'policies'/BUILD/name
    policy.mkdir(parents=True, exist_ok=True)
    for file in ('manifest.header.bin', 'trusted-key.bin', 'verification.json'):
        shutil.copyfile(folder/file, policy/file)
    for path in target.iterdir():
        if b'PRIVATE KEY' in path.read_bytes()[:1 << 20]:
            raise SystemExit(f'{path} contains private key material')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--only', choices=sorted(VOLUMES), action='append')
    args = parser.parse_args()
    signer = module('vr_manifest', KIT/'tools/manifest.py')
    dylib = library()
    summary = {}
    for name in args.only or ['OS', 'SystemOS']:
        folder, record = sign(name, signer)
        print(f'{name}: signed {record["block_count"]} blocks, table {record["hash_table_sha256"]}', flush=True)
        report = verify(name, folder, dylib)
        publish(name, folder)
        summary[name] = dict(volume_uuid=record['volume_uuid'], image_bytes=record['image_bytes'],
                             block_count=record['block_count'], image_sha256=record['image_sha256'],
                             vroot_bytes=record['block_count'] * 32, vroot_sha256=record['hash_table_sha256'],
                             manifest_header_sha256=hashlib.sha256((folder/'manifest.header.bin').read_bytes()).hexdigest(),
                             trusted_key_sha256=record['trusted_key_sha256'],
                             c_verified=report['real_c_signature_and_block_verification'])
        print(json.dumps(summary[name], indent=2), flush=True)
    previous = OUT/'policy-summary.json'
    merged = json.loads(previous.read_text()) if previous.exists() else {}
    merged.update(summary)
    previous.write_text(json.dumps(merged, indent=2) + '\n')


if __name__ == '__main__':
    main()
