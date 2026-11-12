#!/usr/bin/env python3
"""Smoothness of the render server's frames while something animates: commits (type 1 records with passes) closer than 100 ms
to the one before are animation frames; how many came 8.33 ms apart (one 120 Hz vsync, < 10 ms), two vsyncs (< 18.5), three or
more; the share of time spent in frames longer than one vsync; and the longest. Usage: smooth.py TRACE..."""
import struct, sys
for path in sys.argv[1:]:
    raw = open(path, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    C = sorted([r[3] for r in recs if r[0] == 1 and r[6] > 0])
    iv = [b - a for a, b in zip(C, C[1:]) if b - a < 100000]
    if not iv: print(path, 'no frames'); continue
    one = sum(1 for v in iv if v < 10000); two = sum(1 for v in iv if 10000 <= v < 18500); more = len(iv) - one - two
    slow_time = sum(v - 8333 for v in iv if v >= 10000)
    print('%-40s frames %5d  1 vsync %5.1f%%  2 vsyncs %5.1f%%  3+ %5.1f%%  time lost %5.1f%%  worst %5.1f ms' % (
        path, len(iv), 100 * one / len(iv), 100 * two / len(iv), 100 * more / len(iv), 100 * slow_time / sum(iv), max(iv) / 1000))
