#!/usr/bin/env python3
"""Per command buffer (stage records, ids reused as in stages2.py): SubmitEnd -> first pass GPU begin (queue), its passes' GPU span and
busy, last pass GPU end -> PollDone (completion detection), for all and for slow ones (CommitCall -> Finished > 33 ms). A buffer's
passes are those Turnip recorded between the previous SubmitBegin and its own. GPU counter -> uptime by the lower-envelope fit of
latency2.py. Usage: gputail.py TRACE"""
import bisect, collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[2])
t0 = P[0][2]; win = collections.defaultdict(list)
for p in P: win[int((p[2] - t0) / 2e6)].append((p[4] - p[2], p[2]))
pts = [min(v) for v in win.values() if len(v) > 20]
n = len(pts); mx = sum(t for _, t in pts) / n; my = sum(d for d, _ in pts) / n
slope = sum((t - mx) * (d - my) for d, t in pts) / sum((t - mx) ** 2 for _, t in pts)
icpt = min(p[4] - p[2] - slope * p[2] for p in P)
def cpu(g): return (g - icpt) / (1 + slope)
G = sorted([r for r in recs if r[0] == 12], key=lambda r: r[2])
open_ = {}; bufs = []
for r in G:
    s, i, t = r[6], r[3], r[2]
    if s == 1: open_[i] = {1: t}; bufs.append(open_[i]); continue
    b = open_.get(i)
    if b is not None and s not in b: b[s] = t
pt = [p[2] for p in P]
rows = []
subs = sorted(b[8] for b in bufs if 8 in b)
for b in bufs:
    if not all(k in b for k in (1, 3, 8, 9, 13, 15)): continue
    j = bisect.bisect_left(subs, b[8]); prev = subs[j - 1] if j else 0
    mine = P[bisect.bisect_right(pt, prev):bisect.bisect_right(pt, b[8])]
    if not mine: continue
    gb = cpu(min(p[4] for p in mine)); ge = cpu(max(p[5] for p in mine))
    rows.append(dict(slow=b[15] - b[1] > 33000, queue=gb - b[9], span=ge - gb, busy=sum(p[5] - p[4] for p in mine), tail=b[13] - ge,
                     total=b[15] - b[1], passes=len(mine)))
for name, sel in (('all', rows), ('slow', [r for r in rows if r['slow']])):
    print('== %s n %d' % (name, len(sel)))
    for k in ('queue', 'span', 'busy', 'tail', 'total'):
        v = [r[k] for r in sel]; print('  %-6s p10 %7d p50 %7d p90 %7d p99 %7d us' % (k, q(v, .1), q(v, .5), q(v, .9), q(v, .99)))
# Which pass kinds fill the slow buffers' busy time, and the gaps between their passes.
kinds = collections.Counter(); kn = collections.Counter(); gaps = []
nslow = 0
for b in bufs:
    if not all(k in b for k in (1, 8, 15)) or b[15] - b[1] <= 33000: continue
    j = bisect.bisect_left(subs, b[8]); prev = subs[j - 1] if j else 0
    mine = sorted(P[bisect.bisect_right(pt, prev):bisect.bisect_right(pt, b[8])], key=lambda p: p[4])
    if not mine: continue
    nslow += 1
    for p in mine:
        w, h = p[6] & 0xffff, p[6] >> 16
        k = '%dx%d m%d c%d' % (w, h, p[7] & 0xff, (p[7] >> 8) & 0xff) if w * h >= 1_000_000 else 'small'
        kinds[k] += p[5] - p[4]; kn[k] += 1
    for a, c in zip(mine, mine[1:]): gaps.append(c[4] - a[5])
print('slow buffers', nslow)
for k, v in kinds.most_common(10): print('  %-22s per slow buffer: n %.2f  %.2f ms' % (k, kn[k] / nslow, v / 1000 / nslow))
gaps.sort(); print('  gaps between its passes: n %d p50 %d p90 %d p99 %d sum/buffer %.1f ms' % (len(gaps), q(gaps, .5), q(gaps, .9), q(gaps, .99), sum(g for g in gaps if g > 0) / 1000 / nslow))
