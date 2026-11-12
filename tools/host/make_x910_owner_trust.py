"""Owner trust bundle for the X910 GPU userland: one owner module with the CDHashes of the owner-built Adreno Metal pieces,
then the two original Apple trust modules byte for byte.

Same layout and loader checks as UniXNU scripts/make-owner-trust-bundle.py (sheng): only the owner module is new; the original
static/System bundle (7416ca4f...) must be the input and its two modules are copied unchanged. Apple binaries, AMFI and the
original modules are not modified.

  python tools/make_x910_owner_trust.py <original kernel.macho.trustcache> <trust.json> <out bundle>
trust.json: build-adreno-metal-plugin.py output ({cdhash, daemon_cdhash, turnip_cdhash}).
"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import uuid

ORIGINAL_SHA256 = '7416ca4f8377146626bb284e2133c76bee6cb4e3ee0af5d648b186235a7323a7'


def modules(data):
    count = struct.unpack_from('<I', data)[0]
    starts = struct.unpack_from('<%dI' % count, data, 4)
    ends = list(starts[1:]) + [len(data)]
    return [data[s:e] for s, e in zip(starts, ends)]


def valid_like_the_loader(data):
    # The structural checks of DarwinBoot.c ValidTrustCaches.
    count = struct.unpack_from('<I', data)[0]
    if not 0 < count <= 128:
        return False
    for index in range(count):
        start = struct.unpack_from('<I', data, 4 + 4 * index)[0]
        end = struct.unpack_from('<I', data, 8 + 4 * index)[0] if index + 1 < count else len(data)
        if start < 4 + 4 * count or start & 3 or end > len(data) or end - start < 24 or struct.unpack_from('<I', data, start)[0] != 2:
            return False
        entries = struct.unpack_from('<I', data, start + 20)[0]
        if end - start != 24 + entries * 24:
            return False
        for entry in range(entries):
            at = start + 24 + entry * 24
            if not 1 <= data[at + 20] <= 4 or (entry and data[at - 24:at - 4] >= data[at:at + 20]):
                return False
    return True


def check_owner_bundle(bundle, original):
    """Return the owner CDHashes if bundle = one owner module + the original modules unchanged; raise otherwise."""
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise SystemExit('The original static/System trust bundle differs from the unchanged target input')
    if not valid_like_the_loader(bundle):
        raise SystemExit('The trust bundle would be refused by the boot loader')
    own, *rest = modules(bundle)
    if rest != modules(original):
        raise SystemExit('The original trust modules are not carried byte for byte')
    entries = struct.unpack_from('<I', own, 20)[0]
    if not 1 <= entries <= 8:
        raise SystemExit('Unexpected owner module size')
    return [own[24 + 24 * i:44 + 24 * i].hex() for i in range(entries)]


def main():
    original = Path(sys.argv[1]).read_bytes()
    trust = json.loads(Path(sys.argv[2]).read_text())
    hashes = sorted(bytes.fromhex(trust[key]) for key in ('cdhash', 'daemon_cdhash', 'turnip_cdhash'))
    if len(set(hashes)) != len(hashes) or any(len(h) != 20 for h in hashes):
        raise SystemExit('Owner CDHashes must be three distinct 20-byte values')
    identifier = uuid.uuid5(uuid.NAMESPACE_URL, 'x910-adreno-metal:' + ''.join(h.hex() for h in hashes))
    own = struct.pack('<I16sI', 2, identifier.bytes, len(hashes)) + b''.join(h + bytes([2, 0, 0, 0]) for h in hashes)
    parts = [own, *modules(original)]
    cursor, starts = 4 + 4 * len(parts), []
    for part in parts:
        starts.append(cursor)
        cursor += len(part)
    bundle = struct.pack('<%dI' % (1 + len(parts)), len(parts), *starts) + b''.join(parts)
    check_owner_bundle(bundle, original)
    out = Path(sys.argv[3])
    out.write_bytes(bundle)
    report = dict(bundle_sha256=hashlib.sha256(bundle).hexdigest(), own_cdhashes=[h.hex() for h in hashes],
                  original_bundle_sha256=ORIGINAL_SHA256, original_modules_unchanged=True,
                  purpose='owner trust for the X910 Adreno Metal plugin, Turnip and adrenoprobed only')
    out.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
