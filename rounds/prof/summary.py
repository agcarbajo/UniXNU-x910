#!/usr/bin/env python3
"""One line per perf round: smooth.py time lost, flip intervals in vsyncs (kernel S rows), render-server GPU job p90 / >8 ms, GPU busy in
animation buckets (>30 % busy, 100 ms), commit offset after the previous latch. Usage: summary.py ROUND... (dirs under prof/)"""
import bisect, collections, struct, sys, os
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
for run in sys.argv[1:]:
    tr = os.path.join(run, 'frames-opens.trace'); rings = os.path.join(run, 'diag/diag/files/kernel.rings.txt')
    raw = open(tr, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    C = sorted(r[3] for r in recs if r[0] == 1 and r[6] > 0)
    iv = [b - a for a, b in zip(C, C[1:]) if b - a < 100000]
    lost = 100 * sum(v - 8333 for v in iv if v >= 10000) / max(1, sum(iv)); one = 100 * sum(1 for v in iv if v < 10000) / max(1, len(iv))
    line = '%-10s frames %4d 1vs %4.1f%% lost %4.1f%%' % (os.path.basename(run.rstrip('/')), len(iv), one, lost)
    if os.path.exists(rings):
        L = [l.split() for l in open(rings, errors='replace')]
        T = []
        for t in L:
            if t and t[0] == 'T':
                try: T.append((int(t[4]) / 19.2, int(t[5]) / 19.2, t[8]))
                except Exception: pass
        d = [e - s for s, e, p in T if p == '63' and e > s]
        busy = collections.defaultdict(float)
        for s, e, p in T:
            if e <= s: continue
            b = int(s // 100000)
            while s < e:
                end = min(e, (b + 1) * 100000); busy[b] += end - s; s = end; b += 1
        hot = [v / 100000 for v in busy.values() if v / 100000 > 0.3]
        fl = sorted(int(t[1]) for t in L if t and t[0] == 'S' and len(t) > 2 and t[2] == '4')
        fi = [b - a for a, b in zip(fl, fl[1:]) if b - a < 100000]
        vs = collections.Counter(min(4, max(1, round(x / 8333))) for x in fi)
        lat = sorted(int(t[1]) for t in L if t and t[0] == 'S' and len(t) > 2 and t[2] == '5')
        off = []
        for a, b in zip(C, C[1:]):
            if b - a > 40000: continue
            i = bisect.bisect_right(lat, b) - 1
            if i >= 0: off.append((b - lat[i]) / 1000)
        n = max(1, sum(vs.values()))
        line += ' | jobs p90 %5.1f ms >8ms %4.0f ms | busy %3.0f%% | flips 1:%2.0f%% 2:%2.0f%% 3:%2.0f%% 4+:%2.0f%% | commit-latch p50 %.1f ms' % (
            q(d, .9) / 1000, sum(x for x in d if x > 8000) / 1000, 100 * sum(hot) / max(1, len(hot)),
            100 * vs[1] / n, 100 * vs[2] / n, 100 * vs[3] / n, 100 * vs[4] / n, q(off, .5))
    print(line)
