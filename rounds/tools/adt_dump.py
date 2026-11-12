#!/usr/bin/env python3
"""Print the properties of an Apple device tree (flattened ADT) whose path or name matches a pattern.
Usage: adt_dump.py ADT [REGEX]   (REGEX on 'path:property', default all)"""
import re, struct, sys
b = open(sys.argv[1], 'rb').read(); pat = re.compile(sys.argv[2] if len(sys.argv) > 2 else '.')
def show(raw):
    s = raw.rstrip(b'\0')
    if s and all(32 <= c < 127 or c == 0 for c in s): return repr(s.replace(b'\0', b'|').decode())
    if len(raw) in (4, 8) and len(raw) % 4 == 0: return ' '.join('%#x' % v for v in struct.unpack('<%dI' % (len(raw) // 4), raw))
    return raw[:48].hex() + ('...' if len(raw) > 48 else '') + ' (%d B)' % len(raw)
def node(o, path):
    nprops, nchild = struct.unpack_from('<II', b, o); o += 8; props = []
    for _ in range(nprops):
        pname = b[o:o + 32].split(b'\0')[0].decode(errors='replace'); size = struct.unpack_from('<I', b, o + 32)[0] & 0x7fffffff
        props.append((pname, b[o + 36:o + 36 + size])); o += 36 + ((size + 3) & ~3)
    nm = dict(props).get('name', b'').split(b'\0')[0].decode(errors='replace'); here = path + '/' + nm
    for pname, raw in props:
        if pat.search(here + ':' + pname): print('%s:%s = %s' % (here, pname, show(raw)))
    for _ in range(nchild): o = node(o, here)
    return o
node(0, '')
