#!/usr/bin/env python3
"""Total compositor flips per round and in time windows, from artifacts/ipados27-logs/<label>/untagged-*/slots.txt (x910_fps27's source).
Usage: flipcmp.py LABEL... (X910_ROOT or ~/x910-work/ipados)"""
import os, re, sys, glob
root = os.environ.get('X910_ROOT', os.path.expanduser('~/x910-work/ipados'))
for label in sys.argv[1:]:
    paths = glob.glob(f'{root}/artifacts/ipados27-logs/{label}/untagged-*/slots.txt')
    if not paths: print(label, 'no log'); continue
    rows = []
    for s in re.split(r'^#slot ', open(paths[0], errors='replace').read(), flags=re.M)[1:]:
        m = re.match(r'(\d+) t=(\d+)s', s); f = re.search(r'\[direct scanout\][^\n]*?flips (\d+)', s)
        if m and f: rows.append((int(m.group(2)), int(f.group(1))))
    if not rows: print(label, 'no flips'); continue
    def at(t): return max([f for tt, f in rows if tt <= t] or [rows[0][1]])
    t_unlock = None
    out = [f'{label}: slots {len(rows)} t {rows[0][0]}-{rows[-1][0]} s, flips total {rows[-1][1] - rows[0][1]}']
    for a, b in ((200, 260), (240, 300), (260, 320), (300, 360), (240, 360), (360, 600)):
        out.append(f'{a}-{b}s {at(b) - at(a)}')
    print(' | '.join(out))
