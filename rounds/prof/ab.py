#!/usr/bin/env python3
"""A/B of two render-server frame traces over their app-open phase (the passes from the first 'OPENS' window: the whole trace when it has
only opens): GPU time of the full-screen passes by kind, the mean per pass, commit->complete and commit cadence. Usage: ab.py A.trace B.trace"""
import collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
for path in sys.argv[1:]:
    raw = open(path, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    P = [r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]]
    C = sorted([r for r in recs if r[0] == 1 and r[5] > r[3]], key=lambda c: c[3])
    busy = sum(p[5] - p[4] for p in P)
    k = collections.Counter(); kt = collections.Counter()
    for p in P:
        w, h = p[6] & 0xffff, p[6] >> 16
        if w * h < 4_000_000: key = 'small'
        else: key = '%dx%d c%d %s fl%02x' % (w, h, (p[7] >> 8) & 0xff, {0: 'G', 1: 'Sa', 2: 'S'}.get(p[7] & 0xff), (p[7] >> 16) & 0xff)
        k[key] += 1; kt[key] += p[5] - p[4]
    print('== %s: %d passes, GPU busy in passes %.0f ms, %d command buffers' % (path, len(P), busy / 1000, len(C)))
    for key, us in kt.most_common(8): print('   %-30s n %5d %8.0f ms  mean %5.0f us' % (key, k[key], us / 1000, us / k[key]))
    iv = [b[3] - a[3] for a, b in zip(C, C[1:])]
    d = [c[5] - c[3] for c in C]
    print('   commit interval p50 %d p90 %d us | commit->complete p50 %d p90 %d p99 %d us' % (q(iv, .5), q(iv, .9), q(d, .5), q(d, .9), q(d, .99)))
