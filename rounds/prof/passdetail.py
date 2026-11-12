#!/usr/bin/env python3
"""Shader/geometry details (type 13) of the render server's passes (type 7) grouped by size+kind: fragment instructions, texture
fetches, waves/GPR, samples, bandwidth per sample, vertices, heaviest FS hash. Usage: passdetail.py TRACE [WxH]"""
import collections, struct, sys
raw = open(sys.argv[1], 'rb').read()
want = sys.argv[2] if len(sys.argv) > 2 else None
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = {r[3]: r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]}
D = {r[3]: r for r in recs if r[0] == 13}
MODE = {0: 'GMEM', 1: 'SYS(at)', 2: 'SYS'}
g = collections.defaultdict(list)
for seq, p in P.items():
    w, h = p[6] & 0xffff, p[6] >> 16
    if w * h < 4_000_000: continue
    key = f'{w}x{h} {MODE.get(p[7] & 0xff)} c{(p[7] >> 8) & 0xff} fl{(p[7] >> 16) & 0xff:02x} sw{p[7] >> 24}'
    if want and not key.startswith(want): continue
    g[key].append((p, D.get(seq)))
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
for key, lst in sorted(g.items(), key=lambda kv: -sum(p[5] - p[4] for p, _ in kv[1])):
    us = [p[5] - p[4] for p, _ in lst]
    print(f'== {key} n {len(lst)} GPU us p50 {q(us,.5)} p90 {q(us,.9)} kpx p50 {q([p[9] for p,_ in lst],.5)} draws p50 {q([p[8]&0xffff for p,_ in lst],.5)}')
    ds = [d for _, d in lst if d]
    if not ds: continue
    hashes = collections.Counter(d[11] for d in ds)
    print(f'   fs instr p50 {q([d[6]&0xffff for d in ds],.5)} tex {q([d[6]>>16 for d in ds],.5)} sy {q([d[7]&0xffff for d in ds],.5)} ss {q([d[7]>>16 for d in ds],.5)}'
          f' waves {q([d[8]&0xff for d in ds],.5)} gpr {q([(d[8]>>8)&0xff for d in ds],.5)} samples {q([(d[8]>>16)&0xff for d in ds],.5)} ds {q([d[8]>>24 for d in ds],.5)}'
          f' bw/sample {q([d[9] for d in ds],.5)} verts {q([d[10] for d in ds],.5)}  fs hashes {[("%08x" % h, n) for h, n in hashes.most_common(4)]}')
