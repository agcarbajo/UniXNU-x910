#!/usr/bin/env python3
"""GPU budget of a render-server frame trace: Turnip records (type 7) grouped by kind and size class, with count, total GPU ms, mean us,
and the same per render commit that carried passes (type 1 with r[6] > 0); plus commit cadence inside animations (anim.py's rule).
Usage: budget.py TRACE [TRACE...]"""
import collections, struct, sys
NAMES = {0: 'gmem', 1: 'sys(at)', 2: 'sys', 3: 'copy>img', 4: 'blit', 5: 'clear', 6: 'dispatch', 7: 'bufop', 8: 'img>buf', 9: 'init_hw',
         10: 'closeflush', 11: 'snap', 12: 'cp-in', 13: 'cp-out'}
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
for path in sys.argv[1:]:
    raw = open(path, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    C = sorted(r[3] for r in recs if r[0] == 1 and r[6] > 0)
    runs = []; cur = [C[0]] if C else []
    for a, b in zip(C, C[1:]):
        if b - a < 50000: cur.append(b)
        else:
            if cur[-1] - cur[0] >= 250000: runs.append(cur)
            cur = [b]
    if cur and cur[-1] - cur[0] >= 250000: runs.append(cur)
    af = sum(len(r) - 1 for r in runs); at = sum(r[-1] - r[0] for r in runs)
    iv = [b - a for r in runs for a, b in zip(r, r[1:])]
    print('== %s: commits %d, animations %d, %.1f s, %d frames, %.1f fps, 1-vsync %.1f%%, 2-vsync %.1f%%, 3+ %.1f%%' % (
        path, len(C), len(runs), at / 1e6, af, af / (at / 1e6) if at else 0, 100 * sum(v < 10000 for v in iv) / max(1, len(iv)),
        100 * sum(10000 <= v < 18500 for v in iv) / max(1, len(iv)), 100 * sum(v >= 18500 for v in iv) / max(1, len(iv))))
    g = collections.defaultdict(list)
    for r in recs:
        if r[0] != 7 or not r[4] or r[5] < r[4]: continue
        mode = r[7] & 0xff
        if mode in (9, 10, 11, 12, 13): key = 'per-primary overhead'
        else:
            w, h = r[6] & 0xffff, r[6] >> 16; px = w * h
            if px >= 4_000_000: size = '%dx%d' % (w, h)
            elif px >= 1_000_000: size = '1-4 MP'
            elif px >= 100_000: size = '0.1-1 MP'
            else: size = 'small'
            key = '%-8s %-10s' % (NAMES.get(mode, mode), size)
            if mode <= 2: key += ' c%d fl%02x' % ((r[7] >> 8) & 0xff, (r[7] >> 16) & 0xff)
        g[key].append(r[5] - r[4])
    tot = sum(sum(v) for v in g.values())
    print('   total traced GPU %.0f ms = %.2f ms per commit' % (tot / 1000, tot / 1000 / max(1, len(C))))
    for key, v in sorted(g.items(), key=lambda kv: -sum(kv[1]))[:22]:
        print('   %-36s n %6d  %7.0f ms  %4.1f%%  mean %5d  p50 %5d  p90 %5d us' % (key, len(v), sum(v) / 1000, 100 * sum(v) / tot, sum(v) / len(v), q(v, .5), q(v, .9)))
