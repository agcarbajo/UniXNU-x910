#!/usr/bin/env python3
"""Split each held flip of a sheng-diag=1 round into what the GPU was doing (kernel.rings.txt from x910_log27_export.py).

usage: lat_analyze.py RUN/diag/files/kernel.rings.txt [t0_s t1_s]   (uptime seconds; default: whole file)

Inputs (BootDiagExport.c rings_build):
  S <us> <event> <slot> <validated depth> <fences out> <tag>      events 1 validated 2 fence wait 3 fence passed 4 flip 5 latch 6 retire
                                                                   7 copy offer 8 blank; tag = request pointer >> 4 (24 bits)
  T <fence> <buffers> <submit us> <cp start> <cp end> <level> <status> <pid> <seen retired us> <ring> <prio+1> <role> <cp ring>
    <flight> <replays> <replay us>                                 cp ticks: 19.2 MHz always-on counter, 0 when not stamped
  N <pid> <name>
The CP counter is not the CPU clock: its offset is calibrated as the 1st percentile of the 99th percentile of (submit_us - cp_start_us), i.e. the
shortest queue delays are taken as ~0 (queue delays biased low by that much, durations exact).

Per held flip (event 2 .. 3), over the wait window [W, P]:
  own   = GPU time of the compositor's jobs (the pid that submits most jobs within 2 ms before validations)
  other = GPU time of other processes' jobs (per pid)
  idle  = no stamped job running while the fence was pending (queued behind a ring switch, not yet submitted, or unstamped)
  tail  = P - end of the last job that finished before P (detection latency: display poll + lock)
"""
import collections
import statistics
import sys

path = sys.argv[1]
t0 = float(sys.argv[2]) * 1e6 if len(sys.argv) > 2 else 0
t1 = float(sys.argv[3]) * 1e6 if len(sys.argv) > 3 else 1e18
S, T, names = [], [], {}
for line in open(path, errors='replace'):
    p = line.split()
    if not p:
        continue
    if p[0] == 'S' and len(p) >= 7:
        S.append((int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[5]), p[6]))
    elif p[0] == 'T' and len(p) >= 16:
        T.append(dict(fence=int(p[1]), submit=int(p[3]), cs=int(p[4]), ce=int(p[5]), level=int(p[6]), pid=int(p[8]),
                      seen=int(p[9]), ring=int(p[10]), prio=int(p[11]) - 1, cpring=int(p[13])))
    elif p[0] == 'N' and len(p) >= 3:
        names[int(p[1])] = p[2]
stamped = [j for j in T if j['cs'] and j['ce'] >= j['cs']]
if not stamped:
    sys.exit('no stamped T rows: the round needs sheng-diag=1 (or sheng-gpu-timeline=1)')
d = sorted(j['submit'] - j['cs'] / 19.2 for j in stamped)
# queue delay >= 0 for every job: the offset is at least max(submit - cp_start); the shortest queue delays (~0) sit at the top of d
offset = d[min(len(d) - 1, len(d) * 99 // 100)]
late = sum(1 for j in stamped if j['ce'] / 19.2 + offset > j['seen'] + 50)
print(f'CP offset check: {late} of {len(stamped)} jobs would end after the driver saw them retired (should be ~0)')
for j in stamped:
    j['s'] = j['cs'] / 19.2 + offset
    j['e'] = j['ce'] / 19.2 + offset
    j['q'] = j['s'] - j['submit']
stamped.sort(key=lambda j: j['s'])
# requests
req = collections.defaultdict(dict)
for us, ev, slot, depth, out, tag in S:
    if ev in (1, 2, 3, 4, 5, 6):
        r = req[tag]
        if ev == 1:   # a tag is reused by later requests at the same address: start a fresh record
            if 1 in r:
                req[tag + '#' + str(us)] = r
                req[tag] = r = {}
        r.setdefault(ev, us)
recs = [r for r in req.values() if 1 in r and 4 in r and t0 <= r[1] <= t1]
# the compositor: the pid submitting most jobs within 2 ms before validations
near = collections.Counter()
subs = sorted(T, key=lambda j: j['submit'])
import bisect
keys = [j['submit'] for j in subs]
for r in recs:
    i = bisect.bisect_left(keys, r[1] - 2000)
    while i < len(subs) and subs[i]['submit'] <= r[1]:
        near[subs[i]['pid']] += 1
        i += 1
comp = near.most_common(1)[0][0] if near else -1
print(f'compositor pid {comp} ({names.get(comp, "?")}); jobs {len(T)} stamped {len(stamped)}; requests {len(recs)}; CP offset {offset:.0f} us')
print('per-job GPU ms by pid (stamped):')
by = collections.defaultdict(list)
for j in stamped:
    if t0 <= j['submit'] <= t1:
        by[j['pid']].append((j['e'] - j['s']) / 1000)
for pid, v in sorted(by.items(), key=lambda kv: -sum(kv[1]))[:10]:
    print(f'  {pid:5d} {names.get(pid, "?"):24s} jobs {len(v):5d} total {sum(v):8.1f} ms mean {statistics.mean(v):6.2f} p90 {sorted(v)[int(len(v) * .9)]:6.2f}')
rings = collections.Counter((j['pid'] == comp, j['ring']) for j in stamped if t0 <= j['submit'] <= t1)
print('jobs by (compositor?, ring):', dict(rings))
held = [r for r in recs if 2 in r and 3 in r]
agg = collections.defaultdict(float)
rows = []
for r in held:
    W, P = r[2], r[3]
    own = other = 0.0
    per = collections.Counter()
    covered = []
    last_end = None
    for j in stamped:
        if j['e'] < W or j['s'] > P:
            continue
        a, b = max(W, j['s']), min(P, j['e'])
        if b <= a:
            continue
        covered.append((a, b))
        if j['pid'] == comp:
            own += b - a
        else:
            other += b - a
            per[j['pid']] += b - a
        if j['e'] <= P and (last_end is None or j['e'] > last_end):
            last_end = j['e']
    covered.sort()
    busy, cur = 0.0, None
    for a, b in covered:
        if cur is None or a > cur[1]:
            if cur:
                busy += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    if cur:
        busy += cur[1] - cur[0]
    wait = P - W
    idle = max(0.0, wait - busy)
    tail = P - last_end if last_end else 0.0
    agg['wait'] += wait; agg['own'] += own; agg['other'] += other; agg['idle'] += idle; agg['tail'] += tail
    for pid, v in per.items():
        agg['pid%d' % pid] += v
    rows.append((r[1], wait, own, other, idle, tail, r.get(4, 0) - r[1], (r.get(5, 0) - r.get(4, 0)) if 5 in r else -1))
n = max(1, len(held))
print(f'held flips {len(held)} of {len(recs)}; mean wait {agg["wait"] / n / 1000:.2f} ms = own {agg["own"] / n / 1000:.2f} + '
      f'other {agg["other"] / n / 1000:.2f} (overlap counted once in idle) | GPU idle while pending {agg["idle"] / n / 1000:.2f} | '
      f'detection tail {agg["tail"] / n / 1000:.2f}')
for k, v in sorted(((k, v) for k, v in agg.items() if k.startswith('pid')), key=lambda kv: -kv[1])[:8]:
    pid = int(k[3:])
    print(f'  other pid {pid:5d} {names.get(pid, "?"):24s} {v / n / 1000:6.2f} ms per held flip')
val = [r for r in recs if 4 in r]
vf = sorted((r[4] - r[1]) / 1000 for r in val)
lt = sorted((r[5] - r[4]) / 1000 for r in val if 5 in r)
if vf:
    print(f'validation->flip median {vf[len(vf) // 2]:.1f} p90 {vf[int(len(vf) * .9)]:.1f} ms; latch median {lt[len(lt) // 2] if lt else 0:.1f} ms')
q = sorted(j['q'] / 1000 for j in stamped if j['pid'] == comp and t0 <= j['submit'] <= t1)
if q:
    print(f'compositor queue delay (cp start - submit, offset-calibrated) median {q[len(q) // 2]:.2f} p90 {q[int(len(q) * .9)]:.2f} ms')
print('\nslowest 15 held flips: V(s) wait own other idle tail V->flip latch (ms)')
for row in sorted(rows, key=lambda x: -x[1])[:15]:
    print(f'  {row[0] / 1e6:9.3f} ' + ' '.join(f'{x / 1000:6.2f}' for x in row[1:]))
