#!/usr/bin/env python3
"""Symbolize a helper `sample` file (lines: cache BASE / img ADDR PATH / name TID NAME / s TICK TID PC LR) and print where the
sampled process spent its running time: by thread, by image, and the top functions (self, by PC) per thread group.
Shared-cache addresses go through rounds/ci-re/dsc.py (the 24A446 cache mounted from the IPSW); the plugin and Turnip through atos
with the symbols kept for that build (SYMS dir: NativeAdrenoMetal.dSYM, libvulkan_freedreno.unstripped.dylib).
Usage: symbolize.py SAMPLEFILE SYMSDIR [TOP]"""
import bisect, collections, os, subprocess, sys
sys.path.insert(0, os.path.expanduser('~/x910-build/27/x910-payload/rounds/ci-re'))
from dsc import DSC, Syms  # noqa: E402

path, syms = sys.argv[1], sys.argv[2]
top = int(sys.argv[3]) if len(sys.argv) > 3 else 40
cache_base, images, names, samples = None, [], {}, []
for line in open(path, errors='replace'):
    p = line.rstrip('\n').split(' ', 3)
    if p[0] == 'cache': cache_base = int(p[1], 16)
    elif p[0] == 'img' and len(p) >= 3: images.append((int(p[1], 16), ' '.join(p[2:])))
    elif p[0] == 'name': names[int(p[1])] = p[2] if len(p) > 2 else ''
    elif p[0] == 's':
        q = line.split()
        samples.append((int(q[1]), int(q[2]), int(q[3], 16), int(q[4], 16)))
print(f'{len(samples)} samples, {len(images)} images, {len(names)} threads named, cache base {cache_base and hex(cache_base)}')
d = DSC(); S = Syms(d)
slide = cache_base - 0x180000000 if cache_base else 0
cache_paths = {p for _, p in d.images}
loaded = set()
def cache_name(pc):
    va = pc - slide
    im = S.image_for(va)
    owner = im[1] if im else None
    try: n = S.name(va)
    except Exception: n = None
    return (owner.split('/')[-1] if owner else '?'), (n or hex(va))
# Images outside the shared cache: the plugin, Turnip, the process's own executable.
private = sorted((a, p) for a, p in images if p not in cache_paths)
private_starts = [a for a, _ in private]
def private_image(pc):
    i = bisect.bisect_right(private_starts, pc) - 1
    if i < 0: return None
    a, p = private[i]
    return (a, p) if pc - a < 0x8000000 else None
atos_in = collections.defaultdict(set)
cache_hits = {}
for _, _, pc, _ in samples:
    if pc in cache_hits: continue
    img = private_image(pc)
    if img: atos_in[img].add(pc); cache_hits[pc] = None
    else: cache_hits[pc] = cache_name(pc)
def atos(binary, load, pcs):
    pcs = sorted(pcs)
    out = subprocess.run(['atos', '-arch', 'arm64e', '-o', binary, '-l', hex(load)] + [hex(x) for x in pcs], capture_output=True, text=True).stdout.splitlines()
    return dict(zip(pcs, out)) if len(out) == len(pcs) else {}
sym_for = {'NativeAdrenoMetal': os.path.join(syms, 'NativeAdrenoMetal.dSYM/Contents/Resources/DWARF/NativeAdrenoMetal'),
           'libvulkan_freedreno.dylib': os.path.join(syms, 'libvulkan_freedreno.unstripped.dylib')}
for (load, p), pcs in atos_in.items():
    base = p.split('/')[-1]
    binary = sym_for.get(base)
    res = atos(binary, load, pcs) if binary and os.path.exists(binary) else {}
    for pc in pcs:
        cache_hits[pc] = (base, res.get(pc, hex(pc - load)).split(' (in ')[0])
by_thread = collections.Counter(); by_image = collections.Counter(); by_func = collections.defaultdict(collections.Counter)
ticks = len({t for t, _, _, _ in samples}) or 1
for t, tid, pc, lr in samples:
    tn = names.get(tid) or f'tid{tid}'
    img, fn = cache_hits[pc]
    by_thread[tn] += 1; by_image[img] += 1; by_func[tn][f'{img}: {fn}'] += 1
print(f'ticks {ticks}; a thread running in every tick = 100%')
print('== threads (running samples, % of ticks)')
for tn, n in by_thread.most_common(15): print(f'  {n:7d} {100*n/ticks:6.1f}%  {tn}')
print('== images')
for img, n in by_image.most_common(20): print(f'  {n:7d} {100*n/len(samples):5.1f}%  {img}')
for tn, _ in by_thread.most_common(4):
    print(f'== top functions of {tn}')
    for fn, n in by_func[tn].most_common(top): print(f'  {n:6d} {100*n/by_thread[tn]:5.1f}%  {fn[:150]}')
