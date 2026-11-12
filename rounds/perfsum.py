"""Performance summary of a decoded iPadOS 27 round log: perfsum.py LABEL [LABEL...]
fps intervals (x910_fps27.py), the last [direct scanout] row (flips, held for the GPU, mean/longest wait, waits over 8 ms), the last
[gpu dcvs] and [cpu gov] rows, and the helper's Safari window. Read only."""
import re, subprocess, sys
from pathlib import Path
ROOT = Path('/Volumes/DATA/Proyectos/x910/iPad OS')
for label in sys.argv[1:]:
    dirs = sorted((ROOT / 'artifacts/ipados27-logs' / label).glob('untagged-*'), key=lambda p: p.stat().st_mtime)
    if not dirs: print(label, 'no log'); continue
    d = dirs[-1]; text = (d / 'slots.txt').read_text(errors='replace')
    print(f'== {label} ({d.name}) slots {text.count("#slot ")}')
    print(subprocess.run(['python3', str(ROOT / 'tools/x910_fps27.py'), str(d)], capture_output=True, text=True).stdout.strip())
    for tag in ('[direct scanout]', '[swap stats]', '[gpu dcvs]', '[cpu gov]', '[cpu throttle]', '[clocks]'):
        rows = [l for l in text.splitlines() if l.startswith(tag)]
        if rows:
            r = rows[-1]
            i = r.find('held for the GPU')
            print(r[:200] + (' ... ' + r[i:i+220] if i > 200 else ''))
    m = [l for l in text.splitlines() if l.startswith('[direct scanout]')]
    if m:
        last = m[-1]
        nums = dict(re.findall(r'(\w+)[= ](\d+)', last))
        print('  parsed:', {k: nums[k] for k in list(nums)[:14]})
