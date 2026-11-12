"""Build a DarwinBoot trust-cache sidecar bundle from real Apple IPSW caches.

The bundle layout matches both DarwinBoot's ValidTrustCaches structural check and
the kernel's trust_cache_offsets_t that load_static_trust_cache consumes:

    [u32 num_caches][u32 offset[num_caches]]  then each module at its offset.

Each module keeps its original Apple bytes unchanged (version, uuid, entries).
Module 0 is loaded by the kernel as the static trust cache. Only genuine caches
extracted from the pinned IPSW are accepted; nothing is fabricated or re-signed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / 'artifacts/xnu-ipados17-inputs/ipsw/21H461'
# Pinned IPSW components (sha256 of the IM4P container), iPadOS 17.7.11 21H461.
PINS = {
    'static': ('044-76040-038.dmg.trustcache', '4563bdbf6ed8f72237d45dbba3ccde432634338f95c10d79d5d4631678a97c7c'),
    'system': ('044-76034-038.dmg.trustcache', '9742f3d566369e6c48f63b3dc0740b06c243d13c6650e25bbf44616e13d6d097'),
    'restore': ('044-75545-038.dmg.trustcache', '377229a6742e4cbe0f91375c31ce23a7045428a5098ce1a7253d279862aae66b'),
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def der_tlv(data, at):
    tag = data[at]
    length = data[at + 1]
    at += 2
    if length & 0x80:
        n = length & 0x7F
        length = int.from_bytes(data[at:at + n], 'big')
        at += n
    return tag, at, at + length


def im4p_payload(data):
    tag, body, end = der_tlv(data, 0)
    if tag != 0x30:
        raise ValueError('IM4P is not a DER SEQUENCE')
    fields = []
    at = body
    while at < end and len(fields) < 4:
        t, b, e = der_tlv(data, at)
        fields.append((t, data[b:e]))
        at = e
    if fields[0] != (0x16, b'IM4P'):
        raise ValueError('Not an IM4P container')
    return fields[3][1]


def module_geometry(module):
    version, = struct.unpack_from('<I', module, 0)
    count, = struct.unpack_from('<I', module, 20)
    per = {0: 20, 1: 22, 2: 24}.get(version)
    if per is None or len(module) != 24 + count * per:
        raise ValueError(f'Unexpected trust cache module: version {version} count {count} len {len(module)}')
    return version, count, per


def load_module(key):
    name, pin = PINS[key]
    container = (INPUTS / name).read_bytes()
    if sha(container) != pin:
        raise ValueError(f'{name} container sha mismatch')
    module = im4p_payload(container)
    version, count, per = module_geometry(module)
    return dict(key=key, source=name, module=module, version=version, entries=count, entry_bytes=per)


def build_bundle(modules):
    count = len(modules)
    header = 4 + 4 * count
    offsets = []
    body = b''
    at = header
    for m in modules:
        offsets.append(at)
        body += m['module']
        at += len(m['module'])
    bundle = struct.pack('<I', count) + b''.join(struct.pack('<I', o) for o in offsets) + body
    return bundle, offsets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--modules', nargs='+', default=['static'], choices=list(PINS),
                        help='Caches to include; module 0 is the kernel static trust cache')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    modules = [load_module(k) for k in args.modules]
    bundle, offsets = build_bundle(modules)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(bundle)
    report = dict(bundle_sha256=sha(bundle), bundle_bytes=len(bundle),
                  offsets=offsets, modules=[{k: m[k] for k in ('key', 'source', 'version', 'entries', 'entry_bytes')} for m in modules])
    args.output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
