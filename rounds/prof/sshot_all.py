#!/usr/bin/env python3
"""Where a process's CPU time goes, from the helper's `sshot` file (records "SSHT" tick u32, mach time u64, size u32, kcdata).
Decodes every stackshot with xnu's kcdata.py (in-process), then prints: CPU % per thread from the cumulative cpu_times (first to
last shot), and for threads seen running (ths_state & TH_RUN) the top user frames, symbolized: the shared cache through
rounds/ci-re/dsc.py, the plugin and Turnip through atos (symbols in SYMS by UUID). Optional WINDOW s0:s1 limits the samples.
Usage: sshot_analyze.py FILE SYMSDIR [s0:s1]"""
import collections, io, json, os, struct, subprocess, sys
sys.path.insert(0, os.path.expanduser('~/x910-work/kcdata'))
sys.path.insert(0, os.path.expanduser('~/x910-build/27/x910-payload/rounds/ci-re'))
import kcdata  # noqa: E402
from dsc import DSC, Syms  # noqa: E402

path, syms = sys.argv[1], sys.argv[2]
WANT = int(os.environ.get("TID", "0"))
window = tuple(float(x) for x in sys.argv[3].split(':')) if len(sys.argv) > 3 else None
raw = open(path, 'rb').read()
recs, at = [], 0
while at + 20 <= len(raw) and raw[at:at + 4] == b'SSHT':
    tick, t, size = struct.unpack_from('<IQI', raw, at + 4); recs.append((tick, t, raw[at + 20:at + 20 + size])); at += 20 + size

def decode(buf):
    for kb in kcdata.iterate_kcdatas(io.TextIOWrapper(io.BytesIO(buf))):
        return json.loads('{' + kb.GetJsonRepr() + '}')['kcdata_stackshot']

shots = []
for tick, t, buf in recs:
    try:
        ss = decode(buf)
        if ss and ss.get("task_snapshots"): shots.append((tick, t, ss))
    except Exception as e: pass
first = shots[0][2]
tb = first['mach_timebase_info']; ns = lambda mt: mt * tb['numer'] / tb['denom']
slide = first['shared_cache_dyld_load_info']['imageLoadAddress']
task0 = next(iter(first['task_snapshots'].values()))
images = sorted((d['imageLoadAddress'], ''.join('%02X' % b for b in d['imageUUID'])) for d in task0.get('dyld_load_info', []))
print(f'{len(shots)} stackshots of pid {task0["task_snapshot"]["ts_pid"]} ({task0["task_snapshot"]["ts_p_comm"]}), '
      f'{(ns(shots[-1][1]) - ns(shots[0][1])) / 1e9:.1f} s, {len(images)} images')
known = {}
for f in os.listdir(syms):
    p = os.path.join(syms, f)
    if f.endswith('.dSYM'): p = os.path.join(p, 'Contents/Resources/DWARF', f[:-5])
    out = subprocess.run(['dwarfdump', '--uuid', p], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith('UUID: '): known[line.split()[1].replace('-', '')] = p
d = DSC(); S = Syms(d)
def symbolize(addr):
    va = addr - slide
    im = S.image_for(va)
    if im and va - im[0] < 0x10000000:
        try: n = S.name(va)
        except Exception: n = None
        return im[1].split('/')[-1], n or hex(va)
    best = None
    for load, uuid in images:
        if load <= addr and (best is None or load > best[0]): best = (load, uuid)
    if best and best[1] in known:
        out = subprocess.run(['atos', '-arch', 'arm64e', '-o', known[best[1]], '-l', hex(best[0]), hex(addr)], capture_output=True, text=True).stdout.strip()
        return os.path.basename(known[best[1]]).replace('.unstripped.dylib', '.dylib'), out.split(' (in ')[0]
    return ('image@' + hex(best[0])) if best else '?', hex(addr)
cache = {}
def sym(addr):
    if addr not in cache: cache[addr] = symbolize(addr)
    return cache[addr]
# CPU per thread over the run.
def cpu(th): c = th.get('cpu_times', {}); return c.get('user_usec', 0) + c.get('system_usec', 0)
t0, t1 = shots[0], shots[-1]
th0 = next(iter(t0[2]['task_snapshots'].values()))['thread_snapshots']; th1 = next(iter(t1[2]['task_snapshots'].values()))['thread_snapshots']
span = (ns(t1[1]) - ns(t0[1])) / 1e3
print('== CPU per thread over the run (% of one core)')
rows = []
for tid, th in th1.items():
    before = th0.get(tid); used = cpu(th) - (cpu(before) if before else 0)
    rows.append((used, tid))
for used, tid in sorted(rows, reverse=True)[:12]: print(f'  {100 * used / span:6.1f}%  thread {tid}')
print(f'  total {100 * sum(u for u, _ in rows) / span:.1f}%')
# Running samples: top frame (self) and the deepest frames under each thread.
selfc = collections.defaultdict(collections.Counter); stackc = collections.defaultdict(collections.Counter); runs = collections.Counter()
for tick, t, ss in shots:
    sec = (ns(t) - ns(t0[1])) / 1e9
    if window and not (window[0] <= sec <= window[1]): continue
    for tid, th in next(iter(ss['task_snapshots'].values()))['thread_snapshots'].items():
        if WANT and int(tid) != WANT: continue
        frames = [f['lr'] for f in th.get('user_stack_frames', [])]
        if not frames: continue
        runs[tid] += 1
        img, fn = sym(frames[0]); selfc[tid][f'{img}: {fn}'] += 1
        for fr in frames[1:8]:
            img, fn = sym(fr); stackc[tid][f'{img}: {fn}'] += 1
print('== running samples per thread')
for tid, n in runs.most_common(8): print(f'  {n:6d}  thread {tid}')
for tid, _ in runs.most_common(4):
    print(f'== thread {tid}: top self frames')
    for fn, n in selfc[tid].most_common(25): print(f'  {n:5d} {100 * n / runs[tid]:5.1f}%  {fn[:140]}')
    print(f'== thread {tid}: callers (frames 1-7)')
    for fn, n in stackc[tid].most_common(25): print(f'  {n:5d} {100 * n / runs[tid]:5.1f}%  {fn[:140]}')
