#!/usr/bin/env python3
"""Per command buffer of the render server: commit->complete split into queue wait (commit -> its first pass's GPU start), GPU span (first
start -> last end), GPU busy (sum of its passes) and tail (last end -> completion callback), for heavy (>= KPX) and light buffers.
Passes belong to the buffer whose commit precedes them and whose completion follows them (frames.trace types 1 and 7, GPU times in us
of the same clock as commits only when the trace says so; otherwise the split uses pass order). Usage: cbgap.py TRACE [KPX]"""
import struct, sys, bisect
raw = open(sys.argv[1], 'rb').read(); KPX = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
C = sorted([r for r in recs if r[0] == 1 and r[5] > r[3]], key=lambda c: c[3])
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4])
print('buffers', len(C), 'passes', len(P))
# GPU clock vs CPU clock: compare first pass start with commits
print('sample commit us', C[0][3], 'pass gpu start', P[0][4], 'pass rec t', P[0][2])
