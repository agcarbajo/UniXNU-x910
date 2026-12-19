#!/usr/bin/env python3
"""X910 replacement of UniXNU's build-sheng-source-storage.py (device scripts override the upstream copy in the build tree, so
build-arm-driver.py ShengUfs, the ShengUfs component recipe on arm64e, runs this file).

Build the X910 arm64e source UFS runtime: the X910 ShengUfs fork in normal mode, RamBlock, SourceStorage and the owner root policies.

Derived from UniXNU-ipados27 scripts/build-sheng-source-storage.py (the recipe sheng's 27 kernel links). Differences, all X910:
  * NativeUfs.cpp is the X910 fork (device drivers/ShengUfs, X910-FORK) WITHOUT X910_UFS_PROBE_ONLY: root publication, the fixed iOS 27
    windows inside ipadosroot and the write gates of RootCommands.h (no WRITE(10) unless sheng-data-persist=2 opened a window).
  * NativeRamBlock.cpp is the X910 RamBlock fork (device drivers/RamBlock, X910BigRam.h): a > 2 GiB Data seed runs from RAM when no
    read-write store is open (sheng-data-persist=0/1).
  * The board package sources are the vendored copies in device storage/ (from UniXNU-sheng-ipados27 package/, see storage/PROVENANCE).
    BootReset.c is left out: it maps sheng's SPMI PMIC arbiter and writes its SDAM reboot-reason cell, which is not an X910 value.
  * The signed policy headers (root-policies.bin) are ALSO linked into the kernel (RootPolicyBundle.c, x910_root_policy_bundle): the X910
    DarwinBoot fills no /chosen/memory-map/RootPolicies, so storage/SourceRootPolicies.cpp authenticates the linked copy with the owner key.
The policy directory defaults to $X910_ROOT_POLICY_DIR, else the owner-signed root27 policies in the artifacts tree (never a repository).
Output: build/sheng-source-storage/libShengSourceStorage.a (the defconfig force-loads it) and root-policies.bin.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def helper(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def weak_defaults(source):
    """Zero weak definitions for the weak imports of a diagnostic source.

    The kernel link cannot leave weak imports undefined, so components that are
    not built in get these defaults; a component's own definition wins. Data is
    zero, functions report absence: int returns -1, strings "", other scalars 0, pointers NULL.
    Hidden visibility keeps the static kernel link from binding them at run time.
    """
    import re
    lines = []
    for line in source.read_text().splitlines():
        line = line.strip()
        if not (line.startswith('extern ') and line.endswith('__attribute__((weak_import));')):
            continue
        decl = line[len('extern '):-len('__attribute__((weak_import));')].replace('__attribute__((weak_import))', '').strip()
        call = re.match(r'^(.*?[\s*])([A-Za-z_]\w*)\s*\((.*)\)$', decl)
        if call and '(*' not in decl.split(call.group(2))[0]:
            ret = call.group(1).strip()
            body = ('' if ret == 'void' else ' return -1;' if ret == 'int' else
                    ' return "";' if ret.replace(' ', '') in ('constchar*', 'char*') else ' return 0;')
            lines.append(f'__attribute__((weak, visibility("hidden"))) {decl} {{{body} }}')
        else:
            lines.append(f'__attribute__((weak, visibility("hidden"))) {decl};')
    # Quoted headers are resolved next to the source, which the generated file is not.
    includes = [l.replace('#include "', f'#include "{source.parent}/') for l in source.read_text().splitlines()
                if l.startswith('#include')]
    # Element types the declarations name are defined in the source itself.
    named = set(re.findall(r'struct (\w+)', '\n'.join(lines)))
    includes += [m.group(0) for m in re.finditer(r'^struct (\w+) \{[^;{}]*(?:;[^;{}]*)*\};', source.read_text(), re.M)
                 if m.group(1) in named]
    # The defaults keep the declarations' unnamed parameters.
    pragma = ['#pragma clang diagnostic ignored "-Wc23-extensions"']
    return '\n'.join(includes + pragma + lines) + '\n'


DEFAULT_POLICIES = '/Volumes/DATA/Proyectos/x910/iPad OS/artifacts/ipados-root27/policies/ipados-27.0.1-24A446'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, default=ROOT)
    parser.add_argument('--device', type=Path, default=Path(os.environ['UNIXNU_DEVICE']) if os.environ.get('UNIXNU_DEVICE') else None)
    parser.add_argument('--storage-source', type=Path)
    parser.add_argument('--policy-dir', type=Path, default=Path(os.environ.get('X910_ROOT_POLICY_DIR', DEFAULT_POLICIES)),
                        help='Directory containing OS/ and SystemOS/ signed policies and verification.json')
    args = parser.parse_args()
    tree = args.tree.resolve()
    if not args.device:
        parser.error('UNIXNU_DEVICE is not set; run through unixnu build kernel or pass --device')
    device = args.device.resolve()
    storage = (args.storage_source or tree / 'refer/IOStorageFamily').resolve()
    build_id = os.environ.get('UNIXNU_IPSW_BUILD')
    if not build_id:
        parser.error('UNIXNU_IPSW_BUILD is not set; run through unixnu build kernel')
    policies = args.policy_dir.expanduser().resolve()
    ufs = device / 'drivers/ShengUfs'
    ram = device / 'drivers/RamBlock'
    package = device / 'storage'
    if not (ufs / 'X910-FORK').is_file() or not (ufs / 'X910Layout.h').is_file():
        parser.error(f'{ufs} is not the X910 ShengUfs fork')
    if not (ram / 'X910BigRam.h').is_file():
        parser.error(f'{ram} is not the X910 RamBlock fork')
    subprocess.run(['python3', str(ufs / 'x910/tools/check_x910_source.py'), str(ufs)], check=True)
    if os.environ.get('UNIXNU_XNU_ARCH', 'arm64e') != 'arm64e':
        parser.error('This adapter requires an arm64e iPadOS profile')
    os.environ['UNIXNU_XNU_ARCH'] = 'arm64e'
    if int(os.environ.get('UNIXNU_IOS_VERSION', '0').split('.')[0]) < 27:
        parser.error('This X910 adapter is for iPadOS 27')
    build = helper('source_compile', tree / 'scripts/build-sheng-source-drivers.py')
    headers = helper('source_headers', tree / 'scripts/prepare-storage-headers.py')
    target = helper('source_target', tree / 'scripts/kernel_target.py')
    out = tree / 'build/sheng-source-storage'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    header_report = headers.prepare(storage, '7edb88fbae296fb7c8ce2f64e115e116e566d51c', out / 'headers')
    tables_in_userdata = os.environ.get('XNU_SOURCE_STORAGE_TABLES', '') == 'userdata'
    if not tables_in_userdata:
        parser.error('X910: the hash tables live in ipadosroot; set CONFIG_XNU_SOURCE_STORAGE_TABLES="userdata"')
    selected = [name.strip() for name in (os.environ.get('UNIXNU_SOURCE_STORAGE_POLICIES') or
                os.environ.get('XNU_SOURCE_STORAGE_POLICIES', 'OS,SystemOS')).split(',') if name.strip() in ('OS', 'SystemOS')]
    if selected != ['OS', 'SystemOS']:
        parser.error('X910 root27 has two windows: OS and SystemOS')
    key = (policies / 'OS/trusted-key.bin').read_bytes()
    if len(key) != 395 or key != (policies / 'SystemOS/trusted-key.bin').read_bytes():
        parser.error('Both policies must share the same complete explicit owner anchor')
    manifests = []
    for name, prefix in (('OS', 'UNIXNU_ROOT_OS'), ('SystemOS', 'UNIXNU_ROOT_SYSTEMOS')):
        digest, identity = os.environ.get(prefix + '_SHA256'), os.environ.get(prefix + '_UUID')
        if not (digest and identity):
            parser.error(f'the OS profile has no [root] {name.lower()}_image_sha256 and {name.lower()}_volume_uuid')
        verification = json.loads((policies / name / 'verification.json').read_text())
        if (not verification['real_c_signature_and_block_verification'] or verification['image_sha256'] != digest or
                verification['volume_uuid'] != identity.upper() or
                verification['trusted_key_sha256'] != hashlib.sha256(key).hexdigest()):
            parser.error(f'{name}: require complete verification of the actual {build_id} image')
        data = (policies / name / 'manifest.header.bin').read_bytes()
        if len(data) != 544 or data[56:88].hex() != digest:
            parser.error(f'{name}: policy header does not describe the selected image')
        manifests.append(data)
    cursor = 32 + 16 * len(manifests)
    table = bytearray()
    for data in manifests:
        table += struct.pack('<QQ', cursor, len(data))
        cursor += len(data)
    bundle = struct.pack('<8sQQQ', b'VROOTB01', 1, len(manifests), cursor) + table + b''.join(manifests)
    (out / 'root-policies.bin').write_bytes(bundle)
    linked = out / 'RootPolicyBundle.c'
    linked.write_text('#include <stdint.h>\n'
                      f'const uint64_t x910_root_policy_bundle_bytes = {len(bundle)};\n'
                      f'const uint8_t x910_root_policy_bundle[{len(bundle)}] __attribute__((aligned(16))) = {{' +
                      ','.join(str(b) for b in bundle) + '};\n')
    # Weak defaults (absence): BootLog's generated as upstream, and storage/X910WeakDefaults.c for the hooks BootDiagExport,
    # BootLatencyTrace and BootUiTraceProbe name, which sheng's kernel defines in components the X910 kernel does not build.
    boot_log_defaults = out / 'BootLogDefaults.c'
    boot_log_defaults.write_text(weak_defaults(package / 'BootLog.c'))
    defaults = [boot_log_defaults, package / 'X910WeakDefaults.c']
    anchor = out / 'RootAnchor.c'
    anchor.write_text('#include <stdint.h>\nconst uint8_t verified_root_key[395] = {' + ','.join(str(b) for b in key) + '};\n')
    base = out / 'IOBlockStorageDevice.cpp'
    original = (storage / 'IOBlockStorageDevice.cpp').read_text()
    macro = 'OSDefineMetaClassAndAbstractStructors(IOBlockStorageDevice,IOService)'
    if original.count(macro) != 1:
        parser.error('Pinned IOBlockStorageDevice registration macro changed')
    base.write_text(original.replace(macro, '''
extern "C" const OSMetaClass *native_source_storage_parent(void);
OSDefineMetaClassWithInit(IOBlockStorageDevice, IOService, )
IOBlockStorageDevice::MetaClass::MetaClass()
    : OSMetaClass("UniXNUBlockStorageDevice", native_source_storage_parent(), sizeof(IOBlockStorageDevice)) {}
OSDefineAbstractStructors(IOBlockStorageDevice, IOService)
OSDefineOperatorMethods(IOBlockStorageDevice)
'''))
    obj = tree / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837'
    cpp = json.loads((obj / 'iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))
    c = json.loads((obj / 'osfmk/DEVELOPMENT/startup.o.json').read_text().strip().rstrip(','))
    bsd = json.loads((obj / 'bsd/DEVELOPMENT/kern_exec.o.json').read_text().strip().rstrip(','))
    bsd_sources = {'BootWatchdogPolicy.c', 'BootDiagExport.c', 'WifiFirmware.c'}
    includes = ['-I', str(out / 'headers/include'), '-I', str(tree / 'kits/VerifiedRoot/include'),
                '-I', str(tree / 'drivers/VirtioMmioBlock'), '-I', str(tree / '.cache/xnu-work/osfmk')]
    flags = ['-DNATIVE_UFS_SOURCE_API=1', '-DNATIVE_VERIFIED_BLOCK=1', '-DNATIVE_VERIFIED_BLOCK_MULTI_POLICY=1',
             '-DNATIVE_VERIFIED_POLICY_HANDOFF=1', '-DNATIVE_BOOT_PROCESS_CAPTURE=1']
    sources = [base, ufs / 'NativeUfs.cpp', ram / 'NativeRamBlock.cpp',
               package / 'SourceStorage.cpp', package / 'SourceRootPolicies.cpp', package / 'SourceRootBinding.cpp',
               package / 'BootLog.c', *defaults,
               tree / 'kits/VerifiedRoot/src/verified_root.c', tree / 'kits/VerifiedRoot/adapters/xnu_crypto.c', anchor, linked,
               package / 'BootProcessProbe.c', package / 'BootUiTraceProbe.c', package / 'BootProcessWorker.c',
               package / 'BootWatchdogPolicy.c', package / 'BootDiagExport.c', package / 'WifiFirmware.c',
               package / 'BootLatencyTrace.c']
    objects, inputs = [], {}
    # The scratch seed ownership policy is compiled into BootWatchdogPolicy.o.
    # Record the included header as an input of the archive as well.
    seed_policy = package / 'X910SeedOwners.h'
    if seed_policy.is_file():
        inputs[str(seed_policy)] = build.sha(seed_policy)
    objcopy = shutil.which('llvm-objcopy') or '/opt/homebrew/opt/llvm/bin/llvm-objcopy'
    for source in sources:
        record = (bsd if source.name.replace('Defaults.c', '.c') in bsd_sources else c) if source.suffix == '.c' else cpp
        output = out / (source.stem + '.o')
        command = build.compile_command(record, source, output, includes, flags)
        if source == base:
            command.append('-Wno-error')
        result = subprocess.run(command, cwd=record['directory'], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (out / (source.stem + '.command.json')).write_text(json.dumps(command, indent=2) + '\n')
        (out / (source.stem + '.log')).write_text(result.stdout)
        if result.returncode:
            raise SystemExit(result.stdout[-6000:])
        target.check_object(output.read_bytes(), source.name)
        if source.name in ('IOBlockStorageDevice.cpp', 'NativeUfs.cpp', 'NativeRamBlock.cpp'):
            late = output.with_suffix('.late.o')
            subprocess.run([objcopy, '--remove-section=__DATA,__mod_init_func',
                            f'--globalize-symbol=__GLOBAL__sub_I_{source.name}', output, late], check=True)
            output = late
        objects.append(output)
        inputs[str(source)] = build.sha(source)
    # BootReset's PMIC/SDAM writer (sheng hardware) is not built: only BootLog's weak defaults (absence, -1) may define boot_reset_*.
    for path in objects:
        if not path.name.endswith('Defaults.o') and any(name.startswith('_boot_reset_') for name in build.nm(path, '-U')):
            raise SystemExit(f'{path.name} defines boot_reset_* (BootReset.c must stay out of the X910 build)')
    archive = out / 'libShengSourceStorage.a'
    archive.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', archive, *objects], check=True)
    catalog_output = tree / 'build/sheng-ufs/libShengUfs.a'
    catalog_output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(archive, catalog_output)
    fork = (ufs / 'X910-FORK').read_text().split()
    report = dict(archive=str(archive), archive_sha256=build.sha(archive), sources=inputs, headers=header_report,
                  target=target.TRIPLE, policy_dir=str(policies), policy_bundle_sha256=build.sha(out / 'root-policies.bin'),
                  policy_bundle_linked=True, trusted_key_sha256=hashlib.sha256(key).hexdigest(),
                  ufs_fork_commit=fork[fork.index('commit') + 1] if 'commit' in fork else None,
                  mode='X910 normal (root publication, writes only with sheng-data-persist=2)', runtime_qualified=False)
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(archive)


if __name__ == '__main__':
    main()
