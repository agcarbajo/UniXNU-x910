#!/usr/bin/env python3
"""Why the render server's GMEM passes did or did not take the slim tiling (Turnip turnip-slim-gmem.patch: pass record ds bits 2-7, type 13
c >> 26), by pass size, with their GPU time. 0 slim, 1 off, 2 no pass, 3 layout/divisor, 4 idle color written, 5 inputs read without kept
descriptors, 6 no full tiling, 7 no slim tiling, 8 no fewer tiles, 9 binning, 10 subpasses/FDM/views, 11 tile alignment, 12 resolve/depth,
13 idle color first, 14 two kept colors, 15 no kept/idle color or other GMEM attachment, 16 kept format, 17 no layout. Usage: slimwhy.py TRACE"""
import collections, struct, sys
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = {r[3]: r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]}
D = {r[3]: r for r in recs if r[0] == 13}
c = collections.Counter(); t = collections.Counter()
for seq, p in P.items():
    if (p[7] & 0xff) != 0 or seq not in D: continue
    w, h = p[6] & 0xffff, p[6] >> 16
    size = 'full' if w * h >= 4_000_000 else 'small'
    why = (D[seq][8] >> 24) >> 2
    if why == 0 and not (p[7] >> 16) & 0x40: why = -1   # a build without the reasons
    c[(size, why)] += 1; t[(size, why)] += p[5] - p[4]
for k in sorted(c): print('%-5s why %2d  n %5d  GPU %7.1f ms  mean %5.0f us' % (k[0], k[1], c[k], t[k] / 1000, t[k] / c[k]))
