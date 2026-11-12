#!/usr/bin/env python3
"""Copy an Apple device tree (flattened ADT) replacing the value of an existing 8-byte property of a node, keeping its size.
Usage: adt_set_u64.py IN OUT NODE-PATH PROPERTY VALUE   (e.g. /device-tree/chosen darwinboot-memory-size 0x1e0000000)"""
import struct, sys
src, out, path, name, value = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5], 0)
b = bytearray(open(src, 'rb').read()); done = []
def node(o, here):
    nprops, nchild = struct.unpack_from('<II', b, o); o += 8; props = []
    start = o
    for _ in range(nprops):
        pname = b[o:o + 32].split(b'\0')[0].decode(errors='replace'); size = struct.unpack_from('<I', b, o + 32)[0] & 0x7fffffff
        props.append((pname, o + 36, size)); o += 36 + ((size + 3) & ~3)
    nm = next((bytes(b[v:v + s]).split(b'\0')[0].decode() for p, v, s in props if p == 'name'), '')
    me = here + '/' + nm
    if me == path:
        for p, v, s in props:
            if p == name:
                assert s == 8, (p, s); struct.pack_into('<Q', b, v, value); done.append(v)
    for _ in range(nchild): o = node(o, me)
    return o
node(0, '')
assert len(done) == 1, done
open(out, 'wb').write(bytes(b)); print('set', path, name, hex(value), 'at', hex(done[0]))
