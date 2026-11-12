#!/usr/bin/env python3
"""Like cmpwait.py, per part of the run: command buffers split into N parts by commit time (the app opens run twice: the second
part has warm pipeline caches). Usage: cmpwait2.py N TRACE..."""
import collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
N = int(sys.argv[1])
for path in sys.argv[2:]:
    raw = open(path, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    C = sorted([r for r in recs if r[0] == 1 and r[5] > r[3]], key=lambda c: c[3])
    print('==', path, len(C), 'command buffers')
    if not C: continue
    t0, t1 = C[0][3], C[-1][3]
    for k in range(N):
        a = t0 + (t1 - t0) * k / N; b = t0 + (t1 - t0) * (k + 1) / N
        part = [c for c in C if a <= c[3] < b or (k == N - 1 and c[3] == t1)]
        w = [c[5] - c[3] for c in part]
        frames = [c for c in part if c[8] > 0]
        print('  part %d (%5.1f s) CBs %4d  commit->complete p50 %6d p90 %6d p99 %6d us' % (k, (b - a) / 1e6, len(part), q(w, .5), q(w, .9), q(w, .99)))
