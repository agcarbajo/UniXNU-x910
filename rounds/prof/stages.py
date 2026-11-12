#!/usr/bin/env python3
"""Per runtime command buffer (type 12 stage records of frames.trace: a = stage, t1 = id, t0 = us), the time between consecutive
stages: 1 CommitCall, 3 CommitRun, 4 Prepared, 5 Handed, 6 Taken, 8 SubmitBegin, 9 SubmitEnd, 12 PollArmed, 13 PollDone, 14 Seen,
15 Finished. Usage: stages.py TRACE..."""
import collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
NAMES = {1: 'CommitCall', 3: 'CommitRun', 4: 'Prepared', 5: 'Handed', 6: 'Taken', 8: 'SubmitBegin', 9: 'SubmitEnd', 12: 'PollArmed', 13: 'PollDone', 14: 'Seen', 15: 'Finished'}
ORDER = [1, 3, 4, 5, 6, 8, 9, 12, 13, 14, 15]
for path in sys.argv[1:]:
    raw = open(path, 'rb').read()
    recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
    by = collections.defaultdict(dict)
    for r in recs:
        if r[0] == 12 and r[3]: by[r[3]].setdefault(r[6], r[2])
    print('==', path, len(by), 'command buffers with stages')
    for a, b in zip(ORDER, ORDER[1:]):
        d = [s[b] - s[a] for s in by.values() if a in s and b in s and s[b] >= s[a]]
        if d: print('  %-11s -> %-11s n %5d p50 %7d p90 %7d p99 %7d us' % (NAMES[a], NAMES[b], len(d), q(d, .5), q(d, .9), q(d, .99)))
    d = [s[15] - s[1] for s in by.values() if 1 in s and 15 in s]
    print('  total CommitCall -> Finished p50 %d p90 %d' % (q(d, .5), q(d, .9)))
