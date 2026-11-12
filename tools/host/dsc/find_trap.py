"""Find the original cache instruction behind a trap PC seen under several unknown slides.

Every PC given is the same instruction under a different shared-region slide; slides are
16 KiB aligned and below a bound, so the unslid address keeps the low 14 bits and lies in the
window allowed by all PCs. Lists BRK instructions there with their image and ObjC method.
Read-only.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
pcs = [int(a, 16) for a in sys.argv[1:]]
sys.argv = [sys.argv[0], os.path.join(ROOT, 'artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld')]
sys.path.insert(0, HERE)
import dsc, images, objcmap
MAX_SLIDE = 0x40000000
low = pcs[0] & 0x3fff
assert all(p & 0x3fff == low for p in pcs)
hi = min(pcs); lo = max(pcs) - MAX_SLIDE
mapper = objcmap.Mapper(0x181d6b32c)
done = set()
found = []
va = (lo & ~0x3fff) | low
while va <= hi:
    try:
        w = struct.unpack('<I', dsc.read(va, 4))[0]
    except KeyError:
        va += 0x4000; continue
    if w & 0xffe0001f == 0xd4200000:   # BRK #imm
        base, path = images.which(va)
        if base not in done:
            try: mapper.image(base)
            except Exception: pass
            done.add(base); mapper.finish()
        found.append((va, (w >> 5) & 0xffff, path, base, mapper.lookup(va)))
    va += 0x4000
for va, imm, path, base, m in found:
    print(hex(va), 'brk #%d' % imm, path.split('/')[-1], '+' + hex(va - base), m,
          'slides', [hex(p - va) for p in pcs])
print(len(found), 'candidates')
