#!/usr/bin/env python3
"""Where a compositor command buffer's time goes between its kernel submission and the runtime seeing it complete, from frames.trace
(sheng-diag=1). Joins type 8 (kernel submissions, CPU us), type 7 (Turnip passes: CPU record time t0, GPU begin/end t2/t3 in us of the
GPU always-on counter) and type 12 (runtime stages). First checks whether the GPU counter and CLOCK_UPTIME_RAW share a timebase.
Usage: latency.py FILE"""
import collections, struct, sys, statistics as st
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = [r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]]
S = [r for r in recs if r[0] == 8]
G = [r for r in recs if r[0] == 12]
print(len(P), 'passes', len(S), 'submissions', len(G), 'stages')
d = [p[4] - p[2] for p in P]
print('pass GPU begin - CPU record time (us): min %d p10 %d median %d p90 %d max %d' % (min(d), sorted(d)[len(d)//10], st.median(d), sorted(d)[9*len(d)//10], max(d)))
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
# submission -> first pass begin by time order: for each submission, the next pass whose GPU begin is after the submission CPU time
P.sort(key=lambda p: p[4]); begins = [p[4] for p in P]
import bisect
lag = []; gap = []
for s in S:
    i = bisect.bisect_left(begins, s[2])
    if i < len(P): lag.append(P[i][4] - s[2])
print('submission CPU time -> next pass GPU begin (us): p10 %d median %d p90 %d p99 %d' % (q(lag, .1), q(lag, .5), q(lag, .9), q(lag, .99)))
# GPU idle gaps between consecutive passes of this process
for a, b in zip(P, P[1:]): gap.append(b[4] - a[5])
print('gap between consecutive own passes (us): p10 %d median %d p90 %d' % (q(gap, .1), q(gap, .5), q(gap, .9)))
stages = collections.Counter(g[8] for g in G); print('stages', sorted(stages.items()))
