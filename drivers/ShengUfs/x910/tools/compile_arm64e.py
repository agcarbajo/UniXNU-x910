#!/usr/bin/env python3
"""Compile ShengUfs NativeUfs.cpp for arm64e-apple-ios27.0 exactly as upstream's build-sheng-source-storage.py did.

Reuses the recorded upstream command (read-only) from a configured UniXNU tree, substitutes only the source file and the
output object, and runs it with Xcode 26.6. Nothing in the configured tree is written: the object goes to --out.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

DEFAULT_TREE = Path('/Users/agcar/x910-build/27/UniXNU-ipados27/out/sheng/ipados-27.0.1-24A446/sheng_ipados27/tree')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--tree', type=Path, default=DEFAULT_TREE)
parser.add_argument('--syntax-only', action='store_true')
parser.add_argument('-D', dest='defines', action='append', default=[])
args = parser.parse_args()
recorded = json.loads((args.tree / 'build/sheng-source-storage/NativeUfs.command.json').read_text())
directory = json.loads((args.tree / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json')
                       .read_text().strip().rstrip(','))['directory']
original = str(args.tree / 'drivers/ShengUfs/NativeUfs.cpp')
if recorded.count(original) != 1 or recorded.count('-o') != 1:
    raise SystemExit('recorded command does not have the expected shape')
args.out.mkdir(parents=True, exist_ok=True)
obj = args.out.resolve() / (args.source.stem + ".o")
command = []
skip = False
for i, value in enumerate(recorded):
    if skip:
        skip = False
        continue
    if value == original:
        command.append(str(args.source.resolve()))
    elif value == '-o':
        command += ['-o', str(obj)]
        skip = True
    elif value in ('-MD', '-MP'):
        continue
    elif value in ('-MF', '-MJ'):
        skip = True
    else:
        command.append(value)
# The driver's own directory first, so its headers (X910Layout.h, ...) resolve from the patched copy.
command.insert(1, '-I' + str(args.source.resolve().parent))
command += ['-D' + d for d in args.defines]
if args.syntax_only:
    command.append('-fsyntax-only')
env = dict(os.environ, DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
result = subprocess.run(command, cwd=directory, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
(args.out / (args.source.stem + '.log')).write_text(result.stdout)
(args.out / (args.source.stem + '.command.json')).write_text(json.dumps(command, indent=2) + '\n')
warnings = result.stdout.count('warning:')
print(f'{args.source.name}: exit={result.returncode} warnings={warnings}' + ('' if args.syntax_only else f' object={obj}'))
if result.returncode:
    print(result.stdout[-6000:])
sys.exit(result.returncode)
