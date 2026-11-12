#!/usr/bin/env python3
"""Timeline of the longest render-server GPU jobs: kernel CP start/end (kernel.rings.txt T rows) and every Turnip trace record (frames.trace
type 7, GPU us) inside, with the gaps nothing traced covers. Usage: jobtl.py TRACE RINGS [N]"""
import bisect, struct, sys
NAMES = {0: 'gmem', 1: 'sys(at)', 2: 'sys', 3: 'copy>img', 4: 'blit', 5: 'clear', 6: 'dispatch', 7: 'bufop', 8: 'img>buf', 9: 'init_hw',
         10: 'closeflush', 11: 'snap', 12: 'cp-in', 13: 'cp-out'}
raw = open(sys.argv[1], 'rb').read(); N = int(sys.argv[3]) if len(sys.argv) > 3 else 6
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4]); ps = [p[4] for p in P]
T = [l.split() for l in open(sys.argv[2]) if l.startswith('T ')]
jobs = [(int(t[4]) / 19.2, int(t[5]) / 19.2, t) for t in T if int(t[8]) == 63 and int(t[5]) > int(t[4])]
jobs = [j for j in jobs if P and P[0][4] <= j[0] <= P[-1][5]]
print('jobs in trace span', len(jobs))
prev_end = {}
alljobs = sorted([(int(t[4]) / 19.2, int(t[5]) / 19.2, t) for t in T if int(t[5]) > int(t[4])])
for cs, ce, t in sorted(jobs, key=lambda j: j[0] - j[1])[:N]:
    i = bisect.bisect_left([a[0] for a in alljobs], cs)
    before = alljobs[i - 1] if i else None
    print('\nJOB fence %s pid %s buffers %s  CP %.0f us long; previous job (pid %s) ended %.0f us before; ring %s prio %s ran %s switch %s' % (
        t[1], t[8], t[2], ce - cs, before[2][8] if before else '-', cs - before[1] if before else 0, t[10], t[11], t[13], t[14]))
    # other jobs overlapping
    ov = [a for a in alljobs if a[0] < ce and a[1] > cs and a[2] is not t]
    for a in ov: print('   overlapping job pid %s fence %s %.0f..%.0f' % (a[2][8], a[2][1], a[0] - cs, a[1] - cs))
    cur = cs
    for p in P[bisect.bisect_left(ps, cs - 2000):bisect.bisect_right(ps, ce + 50)]:
        m = p[7] & 0xff
        gap = p[4] - cur
        print('   %s%8.0f +%6.0f  %-10s %5dx%-5d%s' % ('GAP %6.0f ' % gap if gap > 300 else ' ' * 11, p[4] - cs, p[5] - p[4], NAMES.get(m, m),
              p[8] & 0xffff if False else (p[6] & 0xffff), p[6] >> 16, ''))
        cur = max(cur, p[5])
    print('   tail %.0f us' % (ce - cur))
