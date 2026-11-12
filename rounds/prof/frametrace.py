#!/usr/bin/env python3
"""Where the render server's GPU time goes, from the plugin's frame trace (frames.trace, sheng-diag=1; NativeBridgeMetalFrontend.mm
TraceRec, 72-byte records). Type 7 records are Turnip's render passes with the GPU's begin/end (t2/t3, microseconds of the always-on
counter); type 1 records are command buffers. Prints per second of activity: GPU busy (sum of pass times), passes and frames; then the
pass kinds (size class, GMEM/SYSMEM, flags, colour attachments) by total GPU time, and the slowest passes.
Usage: frametrace.py FILE [s0:s1]"""
import collections, struct, sys

path = sys.argv[1]
window = tuple(float(x) for x in sys.argv[2].split(':')) if len(sys.argv) > 2 else None
raw = open(path, 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
types = collections.Counter(r[0] for r in recs)
print(f'{len(recs)} records: ' + ' '.join(f't{k}={v}' for k, v in sorted(types.items())))
passes = [r for r in recs if r[0] == 7 and r[4] and r[5] and r[5] >= r[4]]
cbs = [r for r in recs if r[0] == 1]
if not passes: sys.exit('no timed passes')
g0 = min(p[4] for p in passes)
MODE = {0: 'GMEM', 1: 'SYS(at)', 2: 'SYS'}
def kind(p):
    w, h = p[6] & 0xffff, p[6] >> 16
    mode = MODE.get(p[7] & 0xff, '?'); colors = (p[7] >> 8) & 0xff; flags = (p[7] >> 16) & 0xff
    px = w * h
    size = 'full' if px >= 4_000_000 else 'big' if px >= 1_000_000 else 'mid' if px >= 100_000 else 'small'
    f = ''.join(c for bit, c in ((1, 'm'), (2, 'L'), (4, 'u'), (8, 'ld'), (16, 'st'), (32, 'F')) if flags & bit)
    return f'{size:5} {mode:7} c{colors} {f or "-":6} fmt{p[8] >> 16}'
secs = collections.defaultdict(lambda: [0.0, 0])
kinds = collections.defaultdict(lambda: [0.0, 0, 0])
slow = []
for p in passes:
    s = (p[4] - g0) / 1e6
    if window and not (window[0] <= s <= window[1]): continue
    us = p[5] - p[4]
    secs[int(s)][0] += us; secs[int(s)][1] += 1
    k = kinds[kind(p)]; k[0] += us; k[1] += 1; k[2] += p[8] & 0xffff
    slow.append((us, s, kind(p), p[6] & 0xffff, p[6] >> 16, p[8] & 0xffff))
print('== per second (GPU busy ms in passes, passes); busiest 20 seconds')
for s, (us, n) in sorted(secs.items(), key=lambda kv: -kv[1][0])[:20]:
    print(f'  t={s:5d}s busy {us / 1000:7.1f} ms  passes {n:5d}')
total = sum(v[0] for v in kinds.values())
print(f'== pass kinds by GPU time (total {total / 1000:.0f} ms)')
for k, (us, n, draws) in sorted(kinds.items(), key=lambda kv: -kv[1][0])[:25]:
    print(f'  {us / 1000:8.1f} ms {100 * us / total:5.1f}%  n {n:6d}  mean {us / n:7.0f} us  draws/pass {draws / n:5.1f}  {k}')
print('== slowest passes')
for us, s, k, w, h, draws in sorted(slow, reverse=True)[:15]:
    print(f'  {us:7d} us at {s:8.2f}s {w}x{h} draws {draws} {k}')
