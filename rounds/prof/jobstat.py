#!/usr/bin/env python3
"""Render-server GPU jobs from the kernel trace (diag kernel.rings.txt T rows, pid 63): count, total GPU time, p50/p90/p99, the time
in jobs over 8 ms and over 16 ms. Usage: jobstat.py RINGS..."""
import sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
for path in sys.argv[1:]:
    T = [l.split() for l in open(path) if l.startswith('T ')]
    d = [(int(t[5]) - int(t[4])) / 19.2 for t in T if t[8] == '63' and int(t[5]) > int(t[4])]
    print('%-46s jobs %5d GPU %6.0f ms  p50 %5.0f p90 %6.0f p99 %6.0f us  >8ms %5.0f ms (%3d)  >16ms %5.0f ms (%3d)' % (
        path[-46:], len(d), sum(d) / 1000, q(d, .5), q(d, .9), q(d, .99), sum(x for x in d if x > 8000) / 1000, sum(1 for x in d if x > 8000),
        sum(x for x in d if x > 16000) / 1000, sum(1 for x in d if x > 16000)))
