#!/usr/bin/env python3
"""Long render-server jobs (kernel T rows >= MIN us) split by the CP stamps (Turnip modes 12/13): head (CP start -> first primary),
between primaries, inside primaries (and of it, time no traced record covers), tail. Usage: cpsplit.py TRACE RINGS [MIN_US]"""
import bisect, struct, sys
raw = open(sys.argv[1], 'rb').read(); MIN = float(sys.argv[3]) if len(sys.argv) > 3 else 8000
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4]); ps = [p[4] for p in P]
T = [l.split() for l in open(sys.argv[2]) if l.startswith('T ')]
jobs = [(int(t[4]) / 19.2, int(t[5]) / 19.2) for t in T if t[8] == '63' and int(t[5]) > int(t[4])]
jobs = [j for j in jobs if j[1] - j[0] >= MIN and P[0][4] <= j[0] and j[1] <= P[-1][5]]
iu = bw = hd = tl = tot = it = npr = sk = 0
for cs, ce in jobs:
    rs = P[bisect.bisect_left(ps, cs):bisect.bisect_right(ps, ce)]
    ins = sorted(p[4] for p in rs if (p[7] & 0xff) == 12); outs = sorted(p[4] for p in rs if (p[7] & 0xff) == 13)
    pr = [(a, outs[bisect.bisect_left(outs, a)]) for a in ins if bisect.bisect_left(outs, a) < len(outs)]
    if not pr: sk += 1; continue
    tot += ce - cs; npr += len(pr); hd += pr[0][0] - cs; tl += ce - max(b for a, b in pr)
    bw += sum(a2 - b1 for (a1, b1), (a2, b2) in zip(pr, pr[1:]) if a2 > b1)
    for a, b in pr:
        it += b - a; cur = a; cov = 0
        for p in P[bisect.bisect_left(ps, a):bisect.bisect_right(ps, b)]:
            if (p[7] & 0xff) in (12, 13): continue
            s, e = max(p[4], cur), min(p[5], b)
            if e > s: cov += e - s; cur = e
        iu += (b - a) - cov
print('long jobs %d (no stamps %d), span %.0f ms, primaries %d (%.1f a job)' % (len(jobs) - sk, sk, tot / 1000, npr, npr / max(1, len(jobs) - sk)))
for k, v in (('head', hd), ('between primaries', bw), ('inside primaries', it), ('  of it untraced', iu), ('tail', tl)):
    print('  %-20s %7.0f ms  %4.1f%%' % (k, v / 1000, 100 * v / tot))
