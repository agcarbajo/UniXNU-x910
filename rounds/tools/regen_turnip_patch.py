#!/usr/bin/env python3
"""Regenerate patches/mesa/turnip-slim-gmem.patch from the edited .cache/mesa-work tree (run from UniXNU-ipados27)."""
import json, subprocess, tempfile, pathlib, re
root = pathlib.Path('.').resolve()
src = root / '.cache/mesa-work'
pins = json.load(open('scripts/data/adreno-compiler-inputs.json'))
prev = [p for p in pins['patches'] if not p.endswith('turnip-slim-gmem.patch')]
paths = set()
for p in prev:
    paths.update(re.findall(r'^diff --git a/(\S+) b/\1$', (root / p).read_text(), re.M))
mine = ['src/freedreno/vulkan/' + f for f in ['tu_pass.h','tu_pass.cc','tu_device.h','tu_pipeline.h','tu_pipeline.cc','tu_cmd_buffer.h','tu_cmd_buffer.cc','tu_clear_blit.cc','tu_util.cc','tu_util.h','tu_shader.h','tu_shader.cc']]
with tempfile.TemporaryDirectory(dir=root / '.cache') as td:
    t = pathlib.Path(td)
    subprocess.run(['git', 'init', '-q', str(t)], check=True)
    for path in paths | set(mine):
        r = subprocess.run(['git', '-C', str(src), 'show', 'HEAD:' + path], capture_output=True)
        if r.returncode == 0:
            (t / path).parent.mkdir(parents=True, exist_ok=True); (t / path).write_bytes(r.stdout)
    for p in prev:
        r = subprocess.run(['patch', '-p1', '-s', '--forward', '-i', str(root / p)], cwd=t, capture_output=True, text=True)
        if r.returncode: raise SystemExit('apply failed ' + p + r.stdout + r.stderr)
    subprocess.run(['git', 'add', '-A'], cwd=t, check=True)
    subprocess.run(['git', '-c', 'user.email=x@x', '-c', 'user.name=x', 'commit', '-qm', 'base'], cwd=t, check=True)
    for path in mine: (t / path).write_bytes((src / path).read_bytes())
    diff = subprocess.check_output(['git', 'diff'], cwd=t, text=True)
(root / 'patches/mesa/turnip-slim-gmem.patch').write_text(diff)
print('patch bytes', len(diff))
