#!/usr/bin/env python3
"""Render command buffers (type 1 with passes) inside animations: creation->commit wall and thread CPU time, commit->completion callback,
commit interval; for 1-vsync, 2-vsync and longer intervals separately. Usage: cbtime.py TRACE"""
import struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
B = sorted([r for r in recs if r[0] == 1 and r[6] > 0], key=lambda r: r[3])
rows = []
for a, b in zip(B, B[1:]):
    iv = b[3] - a[3]
    if iv >= 50000: continue
    rows.append((iv, b[3] - b[2], b[12] - b[11], (b[5] - b[3]) if b[5] else -1, (a[5] - a[3]) if a[5] else -1, b[2] - a[3], b[6], b[9], (b[2] - a[5]) if a[5] else 0))
for name, lo, hi in (('1 vsync', 0, 10000), ('2 vsyncs', 10000, 18500), ('3+', 18500, 50000)):
    s = [r for r in rows if lo <= r[0] < hi]
    if not s: continue
    print('%-8s n %5d | enc wall p50 %5d p90 %5d | enc cpu p50 %5d p90 %5d | this commit->done p50 %5d p90 %5d | prev commit->done p50 %5d p90 %5d | prev commit->this create p50 %5d p90 %5d | prev done->this create p50 %6d p10 %6d' % (
        name, len(s), q([r[1] for r in s], .5), q([r[1] for r in s], .9), q([r[2] for r in s], .5), q([r[2] for r in s], .9),
        q([r[3] for r in s], .5), q([r[3] for r in s], .9), q([r[4] for r in s], .5), q([r[4] for r in s], .9), q([r[5] for r in s], .5), q([r[5] for r in s], .9),
        q([r[8] for r in s], .5), q([r[8] for r in s], .1)))
