#!/usr/bin/env python3
"""The render server's GPU jobs (kernel GPU trace: diag export files/kernel.rings.txt T rows, CP start/end ticks at 19.2 MHz) against
its Turnip render passes (frames.trace type 7, the same GPU clock): job time, pass time inside, idle inside. Usage: jobs.py TRACE RINGS"""
import bisect, collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4]); ps = [p[4] for p in P]
T = [l.split() for l in open(sys.argv[2]) if l.startswith('T ')]
jobs = [(int(t[4]) / 19.2, int(t[5]) / 19.2) for t in T if int(t[8]) == 63 and int(t[5]) > int(t[4])]
rows = []
for cs, ce in jobs:
    inside = [p for p in P[bisect.bisect_left(ps, cs - 1):bisect.bisect_right(ps, ce + 1)] if p[5] <= ce + 1]
    rows.append((ce - cs, sum(p[5] - p[4] for p in inside)))
for name, sel in (('all', rows), ('long >15 ms', [r for r in rows if r[0] > 15000])):
    print('%-12s jobs %4d  job p50 %6.0f p90 %6.0f us | passes p50 %6.0f | outside passes p50 %6.0f p90 %6.0f us, total %.0f ms' % (
        name, len(sel), q([r[0] for r in sel], .5), q([r[0] for r in sel], .9), q([r[1] for r in sel], .5),
        q([r[0] - r[1] for r in sel], .5), q([r[0] - r[1] for r in sel], .9), sum(r[0] - r[1] for r in sel) / 1000))
