#!/usr/bin/env python3
"""GPU time per presented frame: Turnip records (type 7) sorted by GPU begin, a frame ends with the display twin's copy-back
(img>buf of the display size). Prints the distribution of frame GPU time (sum of record durations) and span (first begin -> last end),
the share of frames over 7.5 ms, and the same without the copy-back and with the work scaled. Usage: framegpu.py TRACE [W H]"""
import struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
path = sys.argv[1]; W = int(sys.argv[2]) if len(sys.argv) > 2 else 2960; H = int(sys.argv[3]) if len(sys.argv) > 3 else 1848
raw = open(path, 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4])
frames = []; cur = []
for p in P:
    cur.append(p)
    if (p[7] & 0xff) == 8 and (p[6] & 0xffff, p[6] >> 16) == (W, H):
        frames.append(cur); cur = []
busy = [sum(p[5] - p[4] for p in f) for f in frames]
span = [f[-1][5] - f[0][4] for f in frames]
cb = [f[-1][5] - f[-1][4] for f in frames]
big = [sum(p[5] - p[4] for p in f if (p[6] & 0xffff) * (p[6] >> 16) >= 4_000_000 and (p[7] & 0xff) == 0) for f in frames]
n = len(frames)
print('%s: frames %d  busy p50 %d p75 %d p90 %d p99 %d us  span p50 %d p90 %d' % (path, n, q(busy, .5), q(busy, .75), q(busy, .9), q(busy, .99), q(span, .5), q(span, .9)))
heavy = [i for i in range(n) if busy[i] >= 3000]
print('  frames >= 3 ms: %d (%.0f%%), their busy mean %.1f ms; of which big GMEM passes %.1f ms, copy-back %.2f ms' % (
    len(heavy), 100 * len(heavy) / max(1, n), sum(busy[i] for i in heavy) / max(1, len(heavy)) / 1000,
    sum(big[i] for i in heavy) / max(1, len(heavy)) / 1000, sum(cb[i] for i in heavy) / max(1, len(heavy)) / 1000))
for lim in (7500,):
    for name, f in (('now', lambda i: busy[i]), ('no copy-back', lambda i: busy[i] - cb[i]), ('no copy-back, GPU +6%', lambda i: (busy[i] - cb[i]) / 1.057),
                    ('no copy-back, work x0.75', lambda i: (busy[i] - cb[i]) * .75), ('no copy-back, work x0.5', lambda i: (busy[i] - cb[i]) * .5)):
        over = sum(1 for i in range(n) if f(i) > lim)
        print('  %-28s frames over %.1f ms: %5d (%.1f%% of all, %.1f%% of heavy)' % (name, lim / 1000, over, 100 * over / max(1, n), 100 * over / max(1, len(heavy))))
h = [0] * 14
for b in busy: h[min(13, b // 2000)] += 1
print('  histogram 2 ms buckets:', h)
