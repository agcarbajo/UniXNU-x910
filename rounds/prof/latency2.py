#!/usr/bin/env python3
"""Per kernel submission of the render server: CPU submit -> GPU begin of its first pass (queueing on the GPU), its GPU busy span,
GPU end of its last pass -> runtime PollDone (completion detection). Corrects the GPU counter to CLOCK_UPTIME_RAW with a linear fit
of the lower envelope of (gpu begin - cpu record). Usage: latency2.py FILE"""
import bisect, collections, struct, sys
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[2])
S = sorted([r for r in recs if r[0] == 8], key=lambda s: s[2])
G = sorted([r for r in recs if r[0] == 12], key=lambda g: g[2])
t0 = P[0][2]
win = collections.defaultdict(list)
for p in P: win[int((p[2] - t0) / 2e6)].append((p[4] - p[2], p[2]))
pts = [min(v) for v in win.values() if len(v) > 20]
n = len(pts); mx = sum(t for _, t in pts) / n; my = sum(d for d, _ in pts) / n
slope = sum((t - mx) * (d - my) for d, t in pts) / sum((t - mx) ** 2 for _, t in pts)
# lower envelope: shift the fit down to the lowest residual
icpt = min(d - slope * t for d, t in [(p[4] - p[2], p[2]) for p in P])
print('clock fit: slope %.1f ppm' % (slope * 1e6))
def cpu(g): return g - (icpt + slope * 0)  # placeholder
def gpu_to_cpu(gt):
    # gt = cpu + icpt + slope*cpu  -> cpu = (gt - icpt)/(1+slope)
    return (gt - icpt) / (1 + slope)
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
rec_times = [p[2] for p in P]
queue = []; busy = []; spans = []
for a, b in zip(S, S[1:] + [None]):
    lo = bisect.bisect_left(rec_times, a[2] - 50000)
    # passes recorded before this submission and after the previous one: Turnip records a pass at end of its render pass, before submit
    prev = S[S.index(a) - 1][2] if S.index(a) else 0
    mine = [p for p in P[lo:bisect.bisect_right(rec_times, a[2])] if p[2] > prev]
    if not mine: continue
    gb = gpu_to_cpu(min(p[4] for p in mine)); ge = gpu_to_cpu(max(p[5] for p in mine))
    queue.append(gb - (a[2] + a[8])); busy.append(sum(p[5] - p[4] for p in mine)); spans.append(ge - gb)
for name, v in (('submit end -> first pass GPU begin', queue), ('GPU busy in its passes', busy), ('first begin -> last end', spans)):
    print('%-40s n %5d p10 %6d median %6d p90 %6d p99 %6d us' % (name, len(v), q(v, .1), q(v, .5), q(v, .9), q(v, .99)))
