"""Rebuild the X910 iPadOS 27 Data disk on this Mac, read only from its inputs: the packed seed (DBRDISK1, the ESP initrd) as the base
and the store backup (backup27_store.py output) on top, page i of the store over logical page i. Writes a sparse raw image.
Usage: build27_data_image.py SEED.dbr STORE.img OUT.img"""
import struct, sys
seed, store, out = sys.argv[1:4]
blob = open(seed, 'rb').read()
magic, version, page, logical, count = struct.unpack_from('<8sIIQQ', blob)
assert magic == b'DBRDISK1' and version == 1 and page == 4096
cursor = 32 + 16 * count
with open(out, 'wb') as f:
    f.truncate(logical)
    for i in range(count):
        offset, length = struct.unpack_from('<QQ', blob, 32 + 16 * i)
        f.seek(offset); f.write(blob[cursor:cursor + length]); cursor += length
    s = open(store, 'rb')
    header = s.read(4096)
    assert header[:8] == b'SHNGDATA'
    pages = struct.unpack_from('<I', header, 16)[0]; bb = (pages + 32767) // 32768
    assert pages * 4096 <= logical, (pages, logical)
    bits = s.read(bb * 4096)
    n = 0
    i = 0
    while i < pages:
        if not (bits[i >> 3] >> (i & 7) & 1): i += 1; continue
        j = i
        while j < pages and (bits[j >> 3] >> (j & 7) & 1) and j - i < 4096: j += 1
        s.seek((1 + bb + i) * 4096); data = s.read((j - i) * 4096)
        f.seek(i * 4096); f.write(data); n += j - i
        i = j
print('image', out, 'logical', logical, 'seed extents', count, 'store pages', n)
