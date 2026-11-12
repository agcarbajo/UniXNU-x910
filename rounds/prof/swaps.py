#!/usr/bin/env python3
"""Display-side truth from the kernel swap ring (kernel.rings.txt S rows): per swap validated -> fence passed -> flip -> latch, and the
latch cadence inside animations (runs of latches under 50 ms apart lasting 250 ms or more). Usage: swaps.py RINGS [SECONDS-FROM-END]"""
import sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
rows = [l.split() for l in open(sys.argv[1]) if l.startswith('S ')]
S = [(int(r[1]), int(r[2]), r[6]) for r in rows]
open_ = {}; swaps = []
for us, e, tag in S:
    if e == 1: open_[tag] = {1: us}; swaps.append(open_[tag])
    elif tag in open_: open_[tag].setdefault(e, us)
if len(sys.argv) > 2:
    lo = S[-1][0] - float(sys.argv[2]) * 1e6; swaps = [s for s in swaps if s[1] >= lo]
lat = sorted(s[5] for s in swaps if 5 in s)
runs = []; cur = lat[:1]
for a, b in zip(lat, lat[1:]):
    if b - a < 50000: cur.append(b)
    else:
        if cur[-1] - cur[0] >= 250000: runs.append(cur)
        cur = [b]
if cur and cur[-1] - cur[0] >= 250000: runs.append(cur)
iv = [b - a for r in runs for a, b in zip(r, r[1:])]
n = max(1, len(iv)); t = sum(r[-1] - r[0] for r in runs)
print('%s: swaps %d latched %d | animations %d, %.1f s, %.1f fps on screen, 1 vsync %.1f%%, 2 %.1f%%, 3+ %.1f%%' % (
    sys.argv[1][-60:], len(swaps), len(lat), len(runs), t / 1e6, len(iv) / (t / 1e6) if t else 0,
    100 * sum(v < 10000 for v in iv) / n, 100 * sum(10000 <= v < 18500 for v in iv) / n, 100 * sum(v >= 18500 for v in iv) / n))
def col(a, b): return [s[b] - s[a] for s in swaps if a in s and b in s]
for name, a, b in (('validated -> flip', 1, 4), ('fence wait', 2, 3), ('flip -> latch', 4, 5), ('validated -> latch', 1, 5)):
    v = col(a, b); print('   %-20s n %5d p50 %6d p90 %6d p99 %6d us' % (name, len(v), q(v, .5), q(v, .9), q(v, .99)))
