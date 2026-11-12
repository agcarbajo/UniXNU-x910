#!/usr/bin/env python3
"""One-line-per-phase summary of perf rounds: cuts the phases (opens = frames-opens past frames-warm, gwarm = frames-gwarm past
frames-opens, gest = frames-gest past frames-gwarm), then per phase: fps inside animations, share of 1/2/3+ vsync intervals, GPU
busy per frame (p50/p90, share over 7.5 ms), render thread CPU per frame (p50/p90). Usage: report.py LABEL..."""
import os, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
def load(p): raw = open(p, 'rb').read(); return [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
def cut(a, b, out):
    if os.path.exists(out) and os.path.getsize(out): return True
    if not (os.path.exists(a) and os.path.exists(b)): return False
    n = os.path.getsize(a) // 72 * 72; data = open(b, 'rb').read()
    if len(data) <= n: return False
    open(out, 'wb').write(data[n:]); return True
for lbl in sys.argv[1:]:
    for phase, a, b in (('opens', 'warm', 'opens'), ('gwarm', 'opens', 'gwarm'), ('gest', 'gwarm', 'gest')):
        out = '%s/cut-%s.trace' % (lbl, phase)
        if not cut('%s/frames-%s.trace' % (lbl, a), '%s/frames-%s.trace' % (lbl, b), out): continue
        recs = load(out)
        B = sorted([r for r in recs if r[0] == 1 and r[6] > 0], key=lambda r: r[3]); C = [r[3] for r in B]
        runs = []; cur = C[:1]
        for x, y in zip(C, C[1:]):
            if y - x < 50000: cur.append(y)
            else:
                if cur[-1] - cur[0] >= 250000: runs.append(cur)
                cur = [y]
        if cur and cur[-1] - cur[0] >= 250000: runs.append(cur)
        iv = [y - x for r in runs for x, y in zip(r, r[1:])]; t = sum(r[-1] - r[0] for r in runs); n = max(1, len(iv))
        P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4]); busy = []; acc = 0
        for p in P:
            acc += p[5] - p[4]
            if (p[7] & 0xff) == 8 and (p[6] & 0xffff, p[6] >> 16) == (2960, 1848): busy.append(acc); acc = 0
        cpu = [(y[11] - x[12]) + (y[12] - y[11]) for x, y in zip(B, B[1:]) if y[3] - x[3] < 50000 and x[10] == y[10]]
        print('%-9s %-5s fps %5.1f  1v %4.1f%% 2v %4.1f%% 3+ %4.1f%% (%4d fr) | GPU/frame p50 %5.2f p90 %5.2f ms, >7.5 ms %4.1f%% | CA thread/frame p50 %4.2f p90 %4.2f ms' % (
            lbl, phase, len(iv) / (t / 1e6) if t else 0, 100 * sum(v < 10000 for v in iv) / n, 100 * sum(10000 <= v < 18500 for v in iv) / n,
            100 * sum(v >= 18500 for v in iv) / n, len(iv), q(busy, .5) / 1000, q(busy, .9) / 1000, 100 * sum(b > 7500 for b in busy) / max(1, len(busy)),
            q(cpu, .5) / 1000, q(cpu, .9) / 1000))
