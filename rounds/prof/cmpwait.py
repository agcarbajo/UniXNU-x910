#!/usr/bin/env python3
"""Summary of a render-server frame trace for A/B: kernel submit call, commit->complete, runtime GPU wait (PollArmed->PollDone),
submit->GPU begin (latency2.py's clock fit). Usage: cmpwait.py TRACE..."""
import collections, struct, subprocess, sys, os
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
for path in sys.argv[1:]:
    raw = open(path, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    S = [r for r in recs if r[0] == 8]; C = [r for r in recs if r[0] == 1]; G = [r for r in recs if r[0] == 12]
    print('==', path, len(recs), 'records')
    v = [s[8] for s in S]; print('  submit call us      p50 %6d p90 %6d p99 %6d n %d' % (q(v, .5), q(v, .9), q(v, .99), len(v)))
    w = [c[5] - c[3] for c in C if c[5] > c[3]]; print('  commit->complete us p50 %6d p90 %6d p99 %6d n %d' % (q(w, .5), q(w, .9), q(w, .99), len(w)))
    by = collections.defaultdict(dict)
    for g in G: by[g[3]].setdefault(g[8], g[2])
    waits = [d[13] - d[12] for d in by.values() if 12 in d and 13 in d and d[13] >= d[12]]
    print('  GPU wait us         p50 %6d p90 %6d p99 %6d n %d' % (q(waits, .5), q(waits, .9), q(waits, .99), len(waits)))
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'latency2.py'), path], capture_output=True, text=True).stdout
    for line in out.splitlines(): print('  ' + line)
