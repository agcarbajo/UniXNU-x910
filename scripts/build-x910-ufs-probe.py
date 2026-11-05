#!/usr/bin/env python3
"""Build the X910 ShengUfs fork as a read-only probe archive for the minimal iPadOS 27 kernel.

Compiles drivers/ShengUfs/NativeUfs.cpp (the X910 fork, see drivers/ShengUfs/X910-FORK) with -DX910_UFS_PROBE_ONLY=1:
NativeUfs as a plain IOService (static metaclass, started by the XNU_NATIVE_UFS personality on the platform expert
device) with its probes, without IOBlockStorageDevice, VerifiedRoot, policies or SourceStorage, so no root is
published and nothing is ever written (startRoot refuses; no write window opens). Same compile recipe as
build-arm-driver.py (IOPlatformExpert.cpo). The fork's static source guard runs first. Output:
build/sheng-ufs/libShengUfs.a, the archive build-xnu-4k-baseline.sh force-loads with CONFIG_XNU_NATIVE_UFS=y.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--tree', type=Path, default=Path(__file__).resolve().parents[1])
args = parser.parse_args()
ROOT = args.tree.resolve()
sys.path.insert(0, str(ROOT / 'scripts'))
from kernel_target import TRIPLE, check_object  # noqa: E402

# The fork lives in the device repository (drivers/ShengUfs). The ShengUfs component is deliberately not selected: that
# would build the full source-storage runtime (policies, SourceStorage) through build-arm-driver.py. unixnu passes the
# device repository in UNIXNU_DEVICE to every archive step.
device = os.environ.get('UNIXNU_DEVICE')
driver = Path(device) / 'drivers/ShengUfs' if device else ROOT / 'drivers/ShengUfs'
source = driver / 'NativeUfs.cpp'
if not (driver / 'X910-FORK').is_file() or not (driver / 'X910Layout.h').is_file():
    raise SystemExit('drivers/ShengUfs is not the X910 fork (X910-FORK / X910Layout.h missing)')
subprocess.run([sys.executable, driver / 'x910/tools/check_x910_source.py', driver], check=True)

recipe = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
record = json.loads(recipe.read_text().strip().rstrip(','))
out = ROOT / 'build/sheng-ufs'
out.mkdir(parents=True, exist_ok=True)
destination = out / 'NativeUfs.o'
arguments, command, index = record['arguments'], [], 0
while index < len(arguments):          # build-arm-driver.py's filtering
    value = arguments[index]
    if value == record['file']:
        command.append(str(source))
    elif value == '-o':
        command += ['-o', str(destination)]
        index += 1
    elif value == '-Xclang' and arguments[index + 1].startswith('-W'):
        index += 1
    elif value in ('-MD', '-MP'):
        pass
    elif value in ('-MF', '-MJ'):
        index += 1
    elif not value.startswith('-W'):
        command.append(value)
    index += 1
command += ['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-Wno-c99-designator', '-Wno-reorder-init-list',
            '-Wno-deprecated-enum-enum-conversion', '-Wno-unnecessary-virtual-specifier',
            '-I', str(driver), '-I', str(ROOT / '.cache/xnu-work/osfmk'),
            '-DX910_UFS_PROBE_ONLY=1', '-mgeneral-regs-only']
(out / 'compile-command.json').write_text(json.dumps(command, indent=2) + '\n')
result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
(out / 'compile.log').write_text(result.stdout)
if result.returncode:
    raise SystemExit(result.stdout[-4000:])
obj = destination.read_bytes()
check_object(obj, 'NativeUfs')
symbols = subprocess.run(['xcrun', 'nm', '-u', destination], capture_output=True, text=True, check=True).stdout.split()
forbidden = [name for name in symbols if 'IOBlockStorageDevice' in name or name.startswith('_vr_') or 'verified_root' in name]
if forbidden:
    raise SystemExit('probe-only object still imports storage/verified-root symbols: ' + ', '.join(forbidden))
archive = out / 'libShengUfs.a'
archive.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', archive, destination], check=True)
fork = (driver / 'X910-FORK').read_text().split()
report = dict(archive=str(archive), archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
              object_sha256=hashlib.sha256(obj).hexdigest(), target=TRIPLE, mode='X910_UFS_PROBE_ONLY',
              fork_commit=fork[fork.index('commit') + 1] if 'commit' in fork else None,
              source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), undefined=symbols)
(out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
print(f'ShengUfs (X910 probe-only): -Werror build and {TRIPLE} object audit passed: {archive}')
