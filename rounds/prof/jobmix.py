#!/usr/bin/env python3
"""GPU time of the render server's long jobs (kernel T rows, CP start/end) by what ran inside (frames.trace type 7 records whose GPU
begin falls inside the job): kind x size class, plus time no record covers (CP stalls between primaries). Usage: jobmix.py TRACE RINGS [MIN_US]"""
import bisect, collections, struct, sys
NAMES = {0: 'gmem', 1: 'sys', 2: 'sys', 3: 'copy>img', 4: 'blit', 5: 'clear', 6: 'dispatch', 7: 'bufop', 8: 'img>buf', 9: 'init', 10: 'flush', 11: 'snap', 12: 'cp', 13: 'cp'}
raw = open(sys.argv[1], 'rb').read(); MIN = float(sys.argv[3]) if len(sys.argv) > 3 else 8000
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4]); ps = [p[4] for p in P]
T = [l.split() for l in open(sys.argv[2]) if l.startswith('T ')]
jobs = [(int(t[4]) / 19.2, int(t[5]) / 19.2) for t in T if t[8] == '63' and int(t[5]) > int(t[4])]
jobs = [j for j in jobs if j[1] - j[0] >= MIN and P[0][4] <= j[0] and j[1] <= P[-1][5]]
by = collections.Counter(); tot = 0; covered = 0
for cs, ce in jobs:
    tot += ce - cs; cur = cs
    for p in P[bisect.bisect_left(ps, cs):bisect.bisect_right(ps, ce)]:
        m = p[7] & 0xff; w, h = p[6] & 0xffff, p[6] >> 16
        size = 'full' if w * h >= 4_000_000 else 'big' if w * h >= 1_000_000 else 'mid' if w * h >= 100_000 else 'small'
        key = NAMES.get(m, m) + ' ' + (size if m not in (9, 10, 11, 12, 13) else '')
        if m == 6: key = 'dispatch ' + ('huge' if w >= 20000 else 'small')
        if m == 0 and w == 1850: key = 'gmem 1850x2962'
        if m == 8 and w == 1850: key = 'img>buf 1850x2962'
        if m == 8 and w == 2960: key = 'img>buf twin 2960x1848'
        d = p[5] - p[4]; by[key] += d
        s, e = max(p[4], cur), min(p[5], ce)
        if e > s: covered += e - s; cur = e
print('jobs >= %.0f us: %d, GPU span %.0f ms, covered by records %.0f ms, uncovered %.0f ms (%.0f%%)' % (MIN, len(jobs), tot / 1000, covered / 1000, (tot - covered) / 1000, 100 * (tot - covered) / tot))
for k, v in by.most_common(16): print('  %-24s %8.0f ms  %4.1f%%' % (k, v / 1000, 100 * v / tot))
