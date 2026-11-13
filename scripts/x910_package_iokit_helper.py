#!/usr/bin/env python3
"""Replace only our signed helper in a COPY of approved use28 addon.

Preserve every other compressed entry byte-for-byte. Extend trustcache for
our ad-hoc-signed build using its actual CodeDirectory hash. Never touch
approved files or device partitions. Candidate directory must not exist.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import zlib
import uuid
from x910_addon_repro_compare import compare, digest, APPROVED_ADDON_SHA256, APPROVED_TRUST_SHA256


def package(addon, helper):
    if addon[:8] != b'NGPUADD2':
        raise ValueError('addon magic')
    count, reserved, total = struct.unpack_from('<IIQ', addon, 8)
    if total != len(addon):
        raise ValueError('addon size')
    at = 24
    records = []
    replaced = 0
    for _ in range(count):
        start = at
        plen, mode, size, packed = struct.unpack_from('<IIQQ', addon, at)
        at += 24
        name = addon[at:at+plen]
        if not name.endswith(b'\0'):
            raise ValueError('entry name')
        name_padded = addon[at:at+((plen+7)&~7)]
        at += (plen+7)&~7
        at += (packed+7)&~7
        if name == b'wifi-bin/x910-helper\0':
            blob = zlib.compress(helper, 9)
            record = struct.pack('<IIQQ',plen,mode,len(helper),len(blob))+name_padded+blob+bytes(-len(blob)%8)
            records.append(record)
            replaced += 1
        else:
            records.append(addon[start:at])
    if at != len(addon) or replaced != 1:
        raise ValueError('expected one helper and no trailing data')
    body = b''.join(records)
    return b'NGPUADD2'+struct.pack('<IIQ',count,reserved,24+len(body))+body


def extend_trustcache(data, cdhash):
    # UniXNU bundle-ipsw-trust layout; same module contract as
    # UniXNU/scripts/trust-append-module.py. Keep all Apple modules intact.
    count, = struct.unpack_from('<I', data)
    if not 1 <= count <= 64 or len(cdhash) != 20:
        raise ValueError('unsupported trust bundle')
    starts = list(struct.unpack_from(f'<{count}I', data, 4)) + [len(data)]
    if starts[0] != 4 + count*4 or starts != sorted(starts):
        raise ValueError('invalid trust bundle offsets')
    modules = [data[starts[i]:starts[i+1]] for i in range(count)]
    for module in modules:
        version, ident, entries = struct.unpack_from('<I16sI', module)
        stride = {0:20, 1:22, 2:24}.get(version)
        if stride is None or len(module) != 24 + entries*stride:
            raise ValueError('unsupported trust module')
    ident = uuid.uuid5(uuid.NAMESPACE_URL, 'org.unixnu.owner:'+cdhash.hex()).bytes
    modules.append(struct.pack('<I16sI', 2, ident, 1) + cdhash + bytes([2,0,0,0]))
    cursor = 4 + len(modules)*4
    offsets = []
    for module in modules:
        offsets.append(cursor)
        cursor += len(module)
    return struct.pack(f'<{len(modules)+1}I', len(modules), *offsets) + b''.join(modules)


def main():
    p=argparse.ArgumentParser()
    for name in ('addon','trustcache','helper','out'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if digest(a.addon)!=APPROVED_ADDON_SHA256 or digest(a.trustcache)!=APPROVED_TRUST_SHA256:
        raise SystemExit('approved input hash mismatch')
    if a.out.exists():
        raise SystemExit('output must be new')
    subprocess.run(['/usr/bin/codesign','--verify','--strict',str(a.helper)],check=True,capture_output=True)
    signature=subprocess.run(['/usr/bin/codesign','-d','--verbose=4',str(a.helper)],check=True,capture_output=True).stderr.decode()
    if not re.search(r'^Hash type=sha256 size=32$',signature,re.M):
        raise SystemExit('unexpected CodeDirectory hash algorithm')
    matches=re.findall(r'^CDHash=([0-9a-f]{40})$',signature,re.M)
    if len(matches)!=1:
        raise SystemExit('expected one helper CDHash')
    a.out.mkdir(parents=True)
    addon=a.out/'kernel.macho.gpuaddon'; trust=a.out/'kernel.macho.trustcache'
    addon.write_bytes(package(a.addon.read_bytes(),a.helper.read_bytes()))
    trust.write_bytes(extend_trustcache(a.trustcache.read_bytes(),bytes.fromhex(matches[0])))
    report=compare(a.addon,a.trustcache,addon,trust)
    if report.get('entry_change_classes') != {'owned_helper':1}:
        raise SystemExit('unexpected addon changes')
    report['original_trust_entries_preserved']=True
    report['signed_own_helper_only']=True
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('candidate addon verified: only owned_helper changed')

if __name__=='__main__':
    main()
