#!/usr/bin/env python3
"""regen_translator_patch.py NAME FILE...: rewrite bridge patch NAME (e.g. 0039-shadow-copy-back-not-merged.patch) as the diff of FILEs
(paths inside the metal2vulkan source) between the pinned HEAD plus every recorded patch before NAME and the current source tree.
Run with the translator source holding all recorded patches, NAME's changes edited in place."""
import os, re, subprocess, sys, pathlib
ROOT = pathlib.Path.home() / 'x910-build/27/UniXNU-ipados27'
SRC = ROOT / '.cache/gpu-reference/metal2vulkan'
PD = ROOT / 'drivers/AdrenoMetal/bridge/patches'
script = (ROOT / 'scripts/build-adreno-metal-bridge.py').read_text()
names = re.findall(r"'(\d{4}-[^']+\.patch)'", script)
name, files = sys.argv[1], sys.argv[2:]
before = names[:names.index(name)]
idx = ROOT / 'build/regen-index'
env = dict(os.environ, GIT_INDEX_FILE=str(idx))
subprocess.run(['git', '-C', str(SRC), 'read-tree', 'HEAD'], env=env, check=True)
for p in before:
    subprocess.run(['git', '-C', str(SRC), 'apply', '--cached', str(PD / p)], env=env, check=True)
diff = subprocess.check_output(['git', '-C', str(SRC), 'diff', '--'] + files, env=env, text=True)
idx.unlink()
(PD / name).write_text(diff)
print(name, len(diff), 'bytes,', len(before), 'patches before it')
