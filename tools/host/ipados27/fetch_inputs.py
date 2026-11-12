#!/usr/bin/env python3
"""Inspect the pinned iPad Pro 13-inch IPSW and fetch only small porting inputs.

Requires Python 3.11+ and the isolated sources/UniXNU-ipados27 checkout.
Does not contact a device, deploy images, or download the whole IPSW.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import tomllib
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / 'sources/UniXNU-ipados27'
PROFILE = UPSTREAM / 'profiles/os/ipados-27.0.1-24A446/profile.toml'
sys.path.insert(0, str(UPSTREAM / 'scripts'))
from unixnu.ipsw import Ipsw, im4p_payload


def decode(data):
    if data.startswith((b'bvx2', b'bvxn', b'bvx-')):
        try:
            import lzfse
        except ImportError:
            # Reuse the already installed decoder. This is an implementation
            # dependency, never an OS-17 input or build output.
            sys.path.insert(0, str(ROOT / 'artifacts/xnu-ipados17-inputs/python-deps'))
            import lzfse
        return lzfse.decompress(data)
    return data


def kernel_slice(data):
    if data[:4] == b'\xca\xfe\xba\xbe':
        count = struct.unpack_from('>I', data, 4)[0]
        slices = [struct.unpack_from('>5I', data, 8 + 20*i) for i in range(count)]
        candidates = [s for s in slices if s[0] == 0x0100000c and s[1] & 0xffffff == 2]
        if len(candidates) != 1:
            raise ValueError('Expected exactly one arm64e slice')
        _, _, at, size, _ = candidates[0]
        data = data[at:at+size]
    if data[:4] != b'\xcf\xfa\xed\xfe':
        raise ValueError('Decoded kernelcache is not Mach-O 64')
    cpu, subtype, filetype = struct.unpack_from('<3I', data, 4)
    if cpu != 0x0100000c or subtype & 0xffffff != 2 or filetype != 0xc:
        raise ValueError(f'Expected arm64e MH_FILESET, got {(cpu, subtype, filetype)}')
    return data


def decode_cache(cache, report, profile):
    for name in ('KernelCache', 'DeviceTree'):
        component = report['components'][name]
        path = cache / Path(component['member']).name
        if hashlib.sha256(path.read_bytes()).hexdigest() != component['sha256']:
            raise ValueError(f'Cached input changed: {path}')
        data = decode(im4p_payload(path.read_bytes()))
        if name == 'KernelCache':
            data = kernel_slice(data)
            digest = hashlib.sha256(data).hexdigest()
            pin = profile['kernel']['prelink']['kernelcache_sha256']
            if digest != pin:
                raise ValueError(f'Kernelcache differs from profile pin: {digest} != {pin}')
            component.update(decompressed_sha256=digest, architecture='arm64e', filetype='MH_FILESET')
            output = cache/'kernelcache.decompressed'
        else:
            output = cache/'DeviceTree.decompressed'
        output.write_bytes(data)
        component.update(decompressed_relative_path=output.name, decompressed_bytes=len(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/ipados27-inputs')
    parser.add_argument('--metadata-only', action='store_true')
    parser.add_argument('--skip-decode', action='store_true', help='Fetch small inputs without a local LZFSE decoder')
    parser.add_argument('--decode-cache', action='store_true', help='Decode and verify cached inputs without network access')
    args = parser.parse_args()
    profile = tomllib.loads(PROFILE.read_text())
    if args.decode_cache:
        cache = args.output/'ipsw'/profile['ipsw']['build']
        report = json.loads((cache/'inputs.json').read_text())
        decode_cache(cache, report, profile)
        (cache/'inputs.json').write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps(report, indent=2))
        return
    context = SimpleNamespace(board=profile, out_root=args.output,
                              option_text=lambda *a: None)
    source = Ipsw(context)
    source.cache.mkdir(parents=True, exist_ok=True)
    (source.cache/'BuildManifest.plist').write_bytes(source.zip.read('BuildManifest.plist'))
    names = ('KernelCache', 'DeviceTree', 'StaticTrustCache',
             'Cryptex1,SystemTrustCache', 'Cryptex1,AppTrustCache',
             'OS', 'Cryptex1,SystemOS', 'Cryptex1,AppOS')
    components = {}
    for name in names:
        try:
            member, size, compressed = source.info(name)
            components[name] = dict(member=member, bytes=size, compressed_bytes=compressed)
        except Exception as error:
            components[name] = dict(error=str(error))
    report = dict(profile=str(PROFILE), target=profile['ipsw'],
                  ipsw_bytes=source.stream.size if source.remote else None,
                  manifest_version=source.manifest['ProductVersion'],
                  manifest_build=source.manifest['ProductBuildVersion'],
                  supported_products=source.manifest['SupportedProductTypes'],
                  selected_identity=source.identity['Info'], components=components,
                  hardware_tested=False, device_writes=False)
    if not args.metadata_only:
        for name in names[:5]:
            if 'error' in components[name]:
                raise ValueError(f'Required component missing: {name}')
            # Guard against a changed manifest turning a small fetch into a
            # multi-gigabyte volume download.
            if components[name]['bytes'] > 512 * 1024**2:
                raise ValueError(f'Small input exceeds 512 MiB limit: {name}')
            path = source.extract(name)
            components[name]['local_path'] = str(path)
            components[name]['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        if not args.skip_decode:
            decode_cache(source.cache, report, profile)
    (source.cache/'inputs.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
