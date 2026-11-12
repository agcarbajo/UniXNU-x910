#!/usr/bin/env python3
"""stages.py with command buffer ids reused (an id is an address): a CommitCall opens a new record for its id. Prints each stage gap
for all buffers and for the slow ones (CommitCall -> Finished over 33 ms), plus SubmitStep (16) gaps by step. Usage: stages2.py TRACE"""
import collections, struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
NAMES = {1: 'CommitCall', 3: 'CommitRun', 4: 'Prepared', 5: 'Handed', 6: 'Taken', 8: 'SubmitBegin', 9: 'SubmitEnd', 12: 'PollArmed', 13: 'PollDone', 14: 'Seen', 15: 'Finished'}
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
G = sorted([r for r in recs if r[0] == 12], key=lambda r: r[2])
open_ = {}; bufs = []
for r in G:
    s, i, t, arg = r[6], r[3], r[2], r[7]
    if s == 1: open_[i] = {'stages': {1: t}, 'steps': [], 'held': []}; bufs.append(open_[i]); continue
    b = open_.get(i)
    if not b: continue
    if s == 16: b['steps'].append((arg, t))
    elif s == 7: b['held'].append(arg)
    elif s not in b['stages']: b['stages'][s] = t
full = [b for b in bufs if 1 in b['stages'] and 15 in b['stages']]
slow = [b for b in full if b['stages'][15] - b['stages'][1] > 33000]
print('buffers', len(full), 'slow', len(slow))
order = [1, 3, 4, 5, 6, 8, 9, 12, 13, 14, 15]
for name, sel in (('all', full), ('slow', slow)):
    print('==', name)
    for a, c in zip(order, order[1:]):
        v = [b['stages'][c] - b['stages'][a] for b in sel if a in b['stages'] and c in b['stages']]
        print('  %-11s -> %-11s n %5d p50 %6d p90 %6d p99 %7d sum %6d ms' % (NAMES[a], NAMES[c], len(v), q(v, .5), q(v, .9), q(v, .99), sum(v) // 1000))
    st = collections.defaultdict(list)
    for b in sel:
        prev = b['stages'].get(8)
        for arg, t in b['steps']:
            if prev is not None: st[arg].append(t - prev)
            prev = t
    for k in sorted(st): print('  submit step %d (from previous step) n %d p50 %d p90 %d p99 %d sum %d ms' % (k, len(st[k]), q(st[k], .5), q(st[k], .9), q(st[k], .99), sum(st[k]) // 1000))
    held = collections.Counter(h & 0xff for b in sel for h in b['held'])
    print('  held reasons', dict(held))
