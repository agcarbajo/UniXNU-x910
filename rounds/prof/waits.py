#!/usr/bin/env python3
"""waits.py: where one thread of a process waits (all samples, any state), from the helper's sshot file: per sample the
top frame and the first frames in QuartzCore / NativeAdrenoMetal / IOKit callers, grouped. Usage: waits.py FILE SYMSDIR TID [s0:s1]
Based on sshot_analyze.py. Where a process's CPU time goes, from the helper's `sshot` file (records "SSHT" tick u32, mach time u64, size u32, kcdata).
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
want = int(sys.argv[3]); window = tuple(float(x) for x in sys.argv[4].split(':')) if len(sys.argv) > 4 else None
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

t0 = shots[0]
states = collections.Counter(); combos = collections.Counter(); deep = collections.Counter(); n = 0
for tick, t, ss in shots:
    sec = (ns(t) - ns(t0[1])) / 1e9
    if window and not (window[0] <= sec <= window[1]): continue
    th = next(iter(ss['task_snapshots'].values()))['thread_snapshots'].get(want) or next(iter(ss['task_snapshots'].values()))['thread_snapshots'].get(str(want))
    if not th: continue
    n += 1
    st = th['thread_snapshot']['ths_state']; run = bool(st & 4)
    frames = [f['lr'] for f in th.get('user_stack_frames', [])]
    if not frames: continue
    top = '%s: %s' % sym(frames[0])
    mine = []
    for fr in frames[1:40]:
        img, fn = sym(fr)
        if img in ('QuartzCore', 'NativeAdrenoMetal', 'IOKit', 'IOSurface', 'Metal', 'IOMobileFramebuffer', 'libdispatch.dylib') or img.startswith('NativeAdreno'):
            mine.append('%s: %s' % (img, fn))
        if len(mine) >= 3: break
    states['run' if run else 'wait'] += 1
    combos[('RUN ' if run else 'WAIT ') + top[:60] + '  <=  ' + ' <- '.join(x[:90] for x in mine)] += 1
    for x in set(mine): deep[x] += 1
print('== thread', want, n, 'samples', dict(states))
for k, c in combos.most_common(30): print('%5d %5.1f%%  %s' % (c, 100 * c / n, k[:330]))
print('== frames on the stack (any of the first 3 of QuartzCore/plugin/IOKit)')
for k, c in deep.most_common(30): print('%5d %5.1f%%  %s' % (c, 100 * c / n, k[:160]))
