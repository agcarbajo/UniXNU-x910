#!/usr/bin/env python3
"""Where a submission's GPU time goes between the render server's primaries (Turnip trace modes 12/13 = the CP reaching a primary's
first / last packet, CP_REG_TO_MEM of the always-on counter; 9 = its init (RB_DONE_TS stamps); 10/11 its closing flush and snapshot):
- cp gap: CP leaves primary k (13) -> CP reaches primary k+1 (12): the CP itself between IBs (kernel/ring, IB fetch)
- drain: CP reaches primary k+1 (12) -> its init begins (RB_DONE_TS of the earlier work): the GPU still finishing earlier work
- in-IB untraced: inside a primary, time no traced record covers. Usage: cpgaps.py TRACE"""
import struct, sys
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0
raw = open(sys.argv[1], 'rb').read()
recs = [struct.unpack_from('<IIQQQQIIIIIIII', raw, o) for o in range(0, len(raw) - 71, 72)]
P = sorted([r for r in recs if r[0] == 7 and r[4] and r[5] >= r[4]], key=lambda p: p[4])
cp_gaps = []; drains = []; last13 = None; pend12 = None
for p in P:
    m = p[7] & 0xff
    if m == 13: last13 = p[4]
    elif m == 12:
        if last13 is not None and 0 <= p[4] - last13 < 100000: cp_gaps.append(p[4] - last13)
        pend12 = p[4]
    elif m == 9 and pend12 is not None:
        if 0 <= p[4] - pend12 < 100000: drains.append(p[4] - pend12)
        pend12 = None
for name, v in (('cp gap (CP between IBs)', cp_gaps), ('drain (earlier work finishing)', drains)):
    print('%-32s n %5d p50 %6.0f p90 %6.0f p99 %7.0f us total %7.1f ms' % (name, len(v), q(v, .5), q(v, .9), q(v, .99), sum(v) / 1000))
