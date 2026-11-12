#!/usr/bin/env python3
"""GPU time by kind of the render server's work in a frame trace with Turnip's transfer trace (gl37+): type 7 records, mode 0-2 render
passes (GMEM, sysmem by autotune, sysmem), 3 copy to an image, 4 blit, 5 clear, 6 dispatch, 7 buffer op, 8 image to buffer, 9 a
primary's tu_init_hw, 10 its closing flush, 11 its preemption snapshot; and the GPU time between consecutive records (nothing traced
ran). Usage: xfer.py TRACE"""
import collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
NAMES = {0: 'pass gmem', 1: 'pass sys(at)', 2: 'pass sys', 3: 'copy->image', 4: 'blit', 5: 'clear', 6: 'dispatch', 7: 'buffer op',
         8: 'image->buffer', 9: 'init_hw', 10: 'close flush', 11: 'preempt snap'}
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4])
by = collections.defaultdict(list)
for p in P: by[p[7] & 0xff].append(p[5] - p[4])
tot = sum(sum(v) for v in by.values())
print('records', len(P), 'GPU traced %.0f ms' % (tot / 1000))
for m in sorted(by):
    v = by[m]
    print('  %-14s n %6d  total %8.0f ms  p50 %6.0f  p90 %6.0f  p99 %6.0f us' % (NAMES.get(m, m), len(v), sum(v) / 1000, q(v, .5), q(v, .9), q(v, .99)))
gaps = [b[4] - a[5] for a, b in zip(P, P[1:]) if 0 < b[4] - a[5] < 50000]
print('  gaps between records <50 ms: n %d total %.0f ms p50 %.0f p90 %.0f p99 %.0f us' % (len(gaps), sum(gaps) / 1000, q(gaps, .5), q(gaps, .9), q(gaps, .99)))
