#!/usr/bin/env python3
"""Smoothness inside animations only: runs of render commits whose gaps all stay under 50 ms and last at least 250 ms (a continuous
animation), then within them the share of 1-vsync intervals (< 10 ms), the effective frame rate and the time lost to longer intervals.
Usage: anim.py ROUNDDIR..."""
import struct, sys, os
for run in sys.argv[1:]:
    raw = open(os.path.join(run, 'frames-opens.trace'), 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    C = sorted(r[3] for r in recs if r[0] == 1 and r[6] > 0)
    runs = []; cur = [C[0]]
    for a, b in zip(C, C[1:]):
        if b - a < 50000: cur.append(b)
        else:
            if cur[-1] - cur[0] >= 250000: runs.append(cur)
            cur = [b]
    if cur[-1] - cur[0] >= 250000: runs.append(cur)
    iv = [b - a for r in runs for a, b in zip(r, r[1:])]
    span = sum(r[-1] - r[0] for r in runs)
    one = sum(1 for v in iv if v < 10000); lost = sum(v - 8333 for v in iv if v >= 10000)
    print('%-10s animations %3d span %5.1f s frames %5d  fps %5.1f  1-vsync %4.1f%%  lost %4.1f%%' % (
        os.path.basename(run.rstrip('/')), len(runs), span / 1e6, len(iv), len(iv) / (span / 1e6), 100 * one / len(iv), 100 * lost / span))
