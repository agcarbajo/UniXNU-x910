#!/usr/bin/env python3
"""Copy an Apple device tree (flattened ADT) adding or replacing one u32 property of /device-tree/defaults.
X910 2026-11-09: kern.vm_compressor = 2 (VM_PAGER_COMPRESSOR_NO_SWAP): in-core compression, no swap file and no freezer; the
freezer's swap writes to the Data volume hung the system (perf22/perf24), and the use menus have no room for the boot-arg.
Usage: adt_add_default.py IN OUT NAME VALUE"""
import struct, sys
src, out, name, value = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4], 0)
b = open(src, 'rb').read()
res = bytearray()
def prop_bytes(n, v):
    raw = struct.pack('<I', v)
    return n.encode().ljust(32, b'\0') + struct.pack('<I', len(raw)) + raw
def node(o, path):
    nprops, nchild = struct.unpack_from('<II', b, o); o += 8
    props = []
    for _ in range(nprops):
        pname = b[o:o + 32].split(b'\0')[0].decode(errors='replace'); size = struct.unpack_from('<I', b, o + 32)[0]
        length = 36 + (((size & 0x7fffffff) + 3) & ~3)
        props.append((pname, b[o:o + length])); o += length
    nm = dict(props).get('name', b'')[36:].split(b'\0')[0].decode(errors='replace')
    here = path + '/' + nm
    if here == '/device-tree/defaults':
        props = [p for p in props if p[0] != name] + [(name, prop_bytes(name, value))]
    res.extend(struct.pack('<II', len(props), nchild))
    for _, raw in props: res.extend(raw)
    for _ in range(nchild): o = node(o, here)
    return o
end = node(0, '')
assert end == len(b) or not b[end:].strip(b'\0'), (end, len(b))
open(out, 'wb').write(bytes(res) + b[end:])
print('wrote', out, len(res), 'bytes (was', end, ')', name, '=', value)
