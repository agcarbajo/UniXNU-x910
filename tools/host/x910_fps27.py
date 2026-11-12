"""Frames per second over an iPadOS 27 round, from the decoded UFS log (artifacts/ipados27-logs/<label>/untagged-*/slots.txt).

Usage: x910_fps27.py <decoded log dir> [--all]
Each log slot (every ~2 s) carries the cumulative compositor flips of [direct scanout] (or copies of [swap stats] when the display
copies instead) and the DPU frame counter range of [dpu] f=a..b over its own 1 s measurement. The script prints, per slot, the
flips per second since the previous slot and, with --all, every slot; without it, a summary (busiest 10 s, distribution) plus the
[x910-batt], [gpu clients] and X910HELPER rows if present. Read only.
"""
import re
import sys
from pathlib import Path

d = Path(sys.argv[1])
text = (d / 'slots.txt').read_text(errors='replace')
slots = re.split(r'^#slot ', text, flags=re.M)[1:]
rows = []
for s in slots:
    m = re.match(r'(\d+) t=(\d+)s', s)
    if not m:
        continue
    t = int(m.group(2))
    flips = re.search(r'\[direct scanout\][^\n]*?flips (\d+)', s)
    copies = re.search(r'\[swap stats\][^\n]*?copy (\d+)', s)
    rows.append((t, int(flips.group(1)) if flips else None, int(copies.group(1)) if copies else None))
rates = []
for (t0, f0, c0), (t1, f1, c1) in zip(rows, rows[1:]):
    if t1 <= t0:
        continue
    presented = (f1 - f0) if f0 is not None and f1 is not None else ((c1 - c0) if c0 is not None and c1 is not None else None)
    if presented is None:
        continue
    rates.append((t0, t1, presented / (t1 - t0)))
if '--all' in sys.argv:
    for t0, t1, r in rates:
        print(f'{t0:5d}-{t1:<5d} {r:7.1f} fps')
if rates:
    best = max(rates, key=lambda x: x[2])
    print(f'slots {len(rows)}, {len(rates)} intervals; peak {best[2]:.1f} fps at {best[0]}-{best[1]} s')
    buckets = {'>=110': 0, '90-110': 0, '60-90': 0, '30-60': 0, '<30': 0}
    for _, _, r in rates:
        k = '>=110' if r >= 110 else '90-110' if r >= 90 else '60-90' if r >= 60 else '30-60' if r >= 30 else '<30'
        buckets[k] += 1
    print('intervals by fps:', buckets)
    active = [r for _, _, r in rates if r >= 30]
    if active:
        print(f'active intervals (>=30 fps): {len(active)}, mean {sum(active)/len(active):.1f} fps, min {min(active):.1f}')
for tag in ('[gpu clients]', '[x910-batt]', '[battery]', '[wifi-nw]'):
    last = [l for l in text.splitlines() if l.startswith(tag)]
    if last:
        print(last[-1][:300])
