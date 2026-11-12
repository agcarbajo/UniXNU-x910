"""Read-only access to the original dyld shared cache by unslid virtual address.

Usage as a module: the cache directory is sys.argv[1] at import time.
"""
import bisect, glob, hashlib, mmap, os, struct, sys
D = sys.argv[1]
maps = []
_mm = {}
for f in sorted(glob.glob(D + '/dyld_shared_cache_arm64*')):
    if f.endswith(('.symbols', 'dyldlinkedit')) or os.path.getsize(f) == 0:
        continue
    with open(f, 'rb') as s:
        h = s.read(0x200)
        if h[:5] != b'dyld_':
            continue
        mo, mc = struct.unpack_from('<2I', h, 16)
        s.seek(mo)
        t = s.read(mc * 32)
        for i in range(mc):
            va, sz, off, mx, ip = struct.unpack_from('<3Q2I', t, i * 32)
            maps.append((va, sz, off, ip, f))
maps.sort()
_starts = [m[0] for m in maps]


def _map(f):
    m = _mm.get(f)
    if m is None:
        with open(f, 'rb') as s:
            m = _mm[f] = mmap.mmap(s.fileno(), 0, access=mmap.ACCESS_READ)
    return m


def read(va, n):
    i = bisect.bisect_right(_starts, va) - 1
    if i >= 0:
        m = maps[i]
        if m[0] <= va < m[0] + m[1]:
            at = m[2] + va - m[0]
            return _map(m[4])[at:at + n]
    raise KeyError(hex(va))


if __name__ == '__main__':
    va = int(sys.argv[2], 16); n = int(sys.argv[3]); out = sys.argv[4]
    data = read(va, n); open(out, 'wb').write(data); print(hashlib.sha256(data).hexdigest())
