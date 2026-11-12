#!/usr/bin/env python3
"""Reads a helper touchlog (x910-helper `touchlog <s> <path>`): one digitizer event per line,
  t_us sender collection_mask nfingers | index identity mask touch range x y | ...
and reports, per sender: event count, report intervals (median, p10/p90, share under 2 ms and over 12 ms), and per contact (a finger
from touch down to up): duration, path length and straight distance in points, end velocity as UIKit would see it from the last two and
last five samples, the largest single-step jump, and whether the edge bit (0x800) was set. Points: the 1480 x 924 landscape frame.
Usage: touchlog.py TOUCH.LOG [W H]"""
import statistics, sys
path = sys.argv[1]; W = float(sys.argv[2]) if len(sys.argv) > 2 else 1480.0; H = float(sys.argv[3]) if len(sys.argv) > 3 else 924.0
events = {}
for line in open(path, errors='replace'):
    parts = line.split('|')
    head = parts[0].split()
    if len(head) < 4: continue
    t, sender, mask = int(head[0]), head[1], int(head[2], 16)
    fingers = []
    for p in parts[1:]:
        f = p.split()
        if len(f) != 7 or f[0] == '-': continue
        fingers.append((int(f[1]), int(f[2], 16), int(f[3]), float(f[5]), float(f[6])))
    events.setdefault(sender, []).append((t, mask, fingers))

def pct(v, q): return sorted(v)[min(len(v) - 1, int(q * len(v)))]
for sender, ev in events.items():
    dts = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if b[0] - a[0] < 100000]
    print('sender %s: %d events' % (sender, len(ev)))
    if dts:
        print('  intervals us: median %d p10 %d p90 %d max %d | <2ms %.0f%% >12ms %.0f%%' % (statistics.median(dts), pct(dts, .1), pct(dts, .9),
              max(dts), 100.0 * sum(d < 2000 for d in dts) / len(dts), 100.0 * sum(d > 12000 for d in dts) / len(dts)))
    contacts = {}; done = []
    for t, mask, fingers in ev:
        for ident, fmask, touch, x, y in fingers:
            c = contacts.setdefault(ident, [])
            if touch: c.append((t, x * W, y * H, fmask))
            elif c: done.append((ident, c)); contacts[ident] = []
    for ident, c in done:
        if len(c) < 2: continue
        dur = (c[-1][0] - c[0][0]) / 1000.0
        length = sum(((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** .5 for a, b in zip(c, c[1:]))
        dx, dy = c[-1][1] - c[0][1], c[-1][2] - c[0][2]
        jump = max(((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** .5 for a, b in zip(c, c[1:]))
        def vel(a, b):
            dt = (b[0] - a[0]) / 1e6
            return ((b[1] - a[1]) / dt, (b[2] - a[2]) / dt) if dt > 0 else (float('inf'), float('inf'))
        v2 = vel(c[-2], c[-1]); v5 = vel(c[-min(5, len(c))], c[-1])
        edge = any(m & 0x800 for _, _, _, m in c)
        print('  contact %d: %d samples %.0f ms, start (%.0f,%.0f) move (%+.0f,%+.0f) pt path %.0f pt, max step %.1f pt, '
              'end v(last2) (%+.0f,%+.0f) v(last5) (%+.0f,%+.0f) pt/s, edge %s' % (ident, len(c), dur, c[0][1], c[0][2], dx, dy, length,
              jump, v2[0], v2[1], v5[0], v5[1], 'yes' if edge else 'no'))
