#!/usr/bin/env python3
"""Measure display latches in kernel.rings.txt, with optional gesture bounds in kernel microseconds."""
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('rings')
parser.add_argument('seconds_from_end', type=float, nargs='?')
parser.add_argument('--gesture-us', type=int, nargs=2, metavar=('START', 'END'),
                    help='measure one gesture and keep long intervals as stalls')
args = parser.parse_args()
if args.gesture_us and (args.seconds_from_end is not None or not 0 <= args.gesture_us[0] < args.gesture_us[1]):
    parser.error('--gesture-us requires increasing nonnegative bounds and excludes SECONDS_FROM_END')

def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
with open(args.rings) as stream:
    rows = [line.split() for line in stream if line.startswith('S ')]
S = [(int(r[1]), int(r[2]), r[6]) for r in rows]
open_ = {}; swaps = []
for us, e, tag in S:
    if e == 1: open_[tag] = {1: us}; swaps.append(open_[tag])
    elif tag in open_: open_[tag].setdefault(e, us)
if args.seconds_from_end is not None and S:
    lo = S[-1][0] - args.seconds_from_end * 1e6; swaps = [s for s in swaps if s[1] >= lo]
if args.gesture_us:
    start, end = args.gesture_us
    swaps = [s for s in swaps if 5 in s and start <= s[5] < end]
lat = sorted(s[5] for s in swaps if 5 in s)
if args.gesture_us:
    runs = [lat] if lat else []
else:
    # Infer active animations only when the caller supplied no gesture bounds.
    runs = []
    cur = lat[:1]
    for a, b in zip(lat, lat[1:]):
        if b - a < 50000:
            cur.append(b)
        else:
            if cur[-1] - cur[0] >= 250000:
                runs.append(cur)
            cur = [b]
    if cur and cur[-1] - cur[0] >= 250000:
        runs.append(cur)
iv = [b - a for r in runs for a, b in zip(r, r[1:])]
n = max(1, len(iv)); t = sum(r[-1] - r[0] for r in runs)
print('%s: swaps %d latched %d | animations %d, %.1f s, %.1f fps on screen, 1 vsync %.1f%%, 2 %.1f%%, 3+ %.1f%%' % (
    args.rings[-60:], len(swaps), len(lat), len(runs), t / 1e6, len(iv) / (t / 1e6) if t else 0,
    100 * sum(v < 10000 for v in iv) / n, 100 * sum(10000 <= v < 18500 for v in iv) / n, 100 * sum(v >= 18500 for v in iv) / n))
if args.gesture_us:
    print('   gesture %.3f s %.1f latches/s | intervals n=%d p95=%.2f ms worst=%.2f ms stalls>=50ms=%d' % (
        (end - start) / 1e6, len(lat) * 1e6 / (end - start),
        len(iv), q(iv, .95) / 1000, max(iv, default=0) / 1000, sum(v >= 50000 for v in iv)))
    if lat:
        print('   leading %.2f ms | trailing %.2f ms' % ((lat[0] - start) / 1000, (end - lat[-1]) / 1000))
def col(a, b): return [s[b] - s[a] for s in swaps if a in s and b in s]
for name, a, b in (('validated -> flip', 1, 4), ('fence wait', 2, 3), ('flip -> latch', 4, 5), ('validated -> latch', 1, 5)):
    v = col(a, b); print('   %-20s n %5d p50 %6d p90 %6d p99 %6d us' % (name, len(v), q(v, .5), q(v, .9), q(v, .99)))
