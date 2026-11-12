#!/usr/bin/env python3
"""The render server's memory over time from gl23's telemetry.log: per snapshot the footprint, resident size, command buffers in
flight and the MEM row (runtime pools, kept empty blocks, dedicated, imports, allocated; Turnip's BO cache). Usage: telemetry.py FILE"""
import re, sys
snap = None
rows = []
for line in open(sys.argv[1], errors='replace'):
    m = re.match(r'=== t=(\d+) footprint=(\d+)M resident=(\d+)M inflight=(\d+)', line)
    if m: snap = dict(t=int(m[1]), fp=int(m[2]), rs=int(m[3]), inflight=int(m[4])); rows.append(snap); continue
    if snap is not None and line.startswith('MEM '): snap['mem'] = line.strip()[4:]
    if snap is not None and line.startswith('S '): snap['S'] = line.strip()[2:60]
for r in rows: print('t=%5ds footprint %5dM resident %5dM inflight %3d | %s' % (r['t'], r['fp'], r['rs'], r['inflight'], r.get('mem', '-')))
