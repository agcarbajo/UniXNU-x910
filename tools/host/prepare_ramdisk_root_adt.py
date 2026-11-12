"""Add the standard XNU RAMDisk placeholder to the reviewed owned-memory ADT."""
from pathlib import Path
import hashlib
import json
import struct
from make_x910_bootstrap_adt import node

ROOT = Path(__file__).resolve().parents[1]
OWNED_SHA = '1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da'


def decode(blob, property_flags=False):
    offset = 0
    def walk(depth):
        nonlocal offset
        if depth > 32 or offset + 8 > len(blob):
            raise ValueError('Truncated or excessively deep ADT')
        count, children = struct.unpack_from('<II', blob, offset)
        offset += 8
        if count > 4096 or children > 4096:
            raise ValueError('Invalid ADT counts')
        props = []
        for _ in range(count):
            if offset + 36 > len(blob): raise ValueError('Truncated property')
            key, length = struct.unpack_from('<32sI', blob, offset)
            if property_flags: length &= 0x7fffffff
            offset += 36
            end = offset + ((length + 3) & ~3)
            if end > len(blob): raise ValueError('Truncated property value')
            props.append((key.split(b'\0')[0].decode('ascii'), blob[offset:offset+length]))
            offset = end
        if len(set(k for k, v in props)) != len(props): raise ValueError('Duplicate property')
        return (props, [walk(depth+1) for _ in range(children)])
    result = walk(0)
    if offset != len(blob): raise ValueError('Trailing ADT data')
    return result


def add_ramdisk(blob):
    tree = decode(blob)
    chosen = []
    def encode(item, parent):
        props, children = item
        names = [v for k, v in props if k == 'name']
        if len(names) != 1 or not names[0].endswith(b'\0'): raise ValueError('Invalid node name')
        name = names[0][:-1].decode('ascii')
        path = '/' if parent is None else parent.rstrip('/') + '/' + name
        if path == '/chosen': chosen.append(item)
        return node(name, [(k,v) for k,v in props if k != 'name'], [encode(c,path) for c in children])
    encode(tree, None)
    if len(chosen) != 1: raise ValueError('Require exactly one chosen node')
    maps = [c for c in chosen[0][1] if dict(c[0]).get('name') == b'memory-map\0']
    if len(maps) > 1: raise ValueError('Duplicate memory-map nodes')
    if not maps:
        maps = [([('name', b'memory-map\0')], [])]
        chosen[0][1].append(maps[0])
    if any(k in ('RAMDisk', 'PackedRAMDisk') for k,v in maps[0][0]):
        raise ValueError('Existing ramdisk property')
    maps[0][0].append(('RAMDisk', bytes(16)))
    return encode(tree, None)


def set_chosen_property(blob, prop, value):
    """Set (or verify) a /chosen property. An existing different value is refused."""
    tree = decode(blob)
    chosen = [c for c in tree[1] if dict(c[0]).get('name') == b'chosen\0']
    if len(chosen) != 1: raise ValueError('Require exactly one chosen node')
    existing = [v for k, v in chosen[0][0] if k == prop]
    if existing and existing != [value]: raise ValueError('Conflicting ' + prop)
    if not existing: chosen[0][0].append((prop, value))
    def encode(item):
        props, children = item
        return node(dict(props)['name'][:-1].decode('ascii'), [(k, v) for k, v in props if k != 'name'], [encode(c) for c in children])
    return encode(tree)


def add_memory_map_placeholder(blob, prop):
    """Append a 16-byte zero memory-map placeholder (e.g. TrustCache) that
    DarwinBoot fills with the real address and size of its sidecar."""
    tree = decode(blob)
    chosen = []
    def encode(item, parent):
        props, children = item
        names = [v for k, v in props if k == 'name']
        if len(names) != 1 or not names[0].endswith(b'\0'): raise ValueError('Invalid node name')
        name = names[0][:-1].decode('ascii')
        path = '/' if parent is None else parent.rstrip('/') + '/' + name
        if path == '/chosen': chosen.append(item)
        return node(name, [(k,v) for k,v in props if k != 'name'], [encode(c,path) for c in children])
    encode(tree, None)
    if len(chosen) != 1: raise ValueError('Require exactly one chosen node')
    maps = [c for c in chosen[0][1] if dict(c[0]).get('name') == b'memory-map\0']
    if len(maps) != 1: raise ValueError('Require exactly one memory-map node')
    if any(k == prop for k, v in maps[0][0]):
        raise ValueError('Existing ' + prop + ' property')
    maps[0][0].append((prop, bytes(16)))
    return encode(tree, None)


def main():
    source = (ROOT/'artifacts/xnu-owned-dram/kernel.macho.adt').read_bytes()
    if hashlib.sha256(source).hexdigest() != OWNED_SHA: raise ValueError('Owned ADT changed')
    out = ROOT/'artifacts/xnu-ramdisk-root-checkpoint'
    adt = add_ramdisk(source)
    (out/'kernel.macho.adt').write_bytes(adt)
    # Deliberately not a filesystem. This test stops before vfs_mountroot.
    disk = bytearray(1024*1024)
    marker = b'X910 RAMDISK TRANSPORT PROBE - NO FILESYSTEM OR IPADOS\n'
    disk[:len(marker)] = marker
    disk[-len(marker):] = marker
    (out/'ramdisk-root-probe.img').write_bytes(disk)
    p = out/'manifest.json'
    m = json.loads(p.read_text())
    m.update(adt_sha256=hashlib.sha256(adt).hexdigest(), requires_loader_owned_dram=True,
             ramdisk_sha256=hashlib.sha256(disk).hexdigest(), ramdisk_bytes=len(disk),
             root_device='md0', filesystem=False, stops_before_mount=True)
    p.write_text(json.dumps(m, indent=2)+'\n')
    print(json.dumps({k:m[k] for k in ('kernel_sha256','adt_sha256','ramdisk_sha256','ramdisk_bytes')},indent=2))


if __name__ == '__main__': main()
