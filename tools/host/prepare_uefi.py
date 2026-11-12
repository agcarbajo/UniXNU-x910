#!/usr/bin/env python3
"""Apply the X910 UFS/UniXNU overlay to an isolated copy of the WinPE tree."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from patch_partition import apply as patch_partition

ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"expected exactly one preimage in {path}: {old[:80]!r}")
    path.write_text(text.replace(old, new))

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--unixnu', type=Path, default=ROOT / 'sources/UniXNU')
    args = p.parse_args()
    repo = args.repo.resolve()
    if repo.name != 'unixnu-gts9u-20261022':
        p.error('use the isolated unixnu-gts9u-20261022 copy, preserving the WinPE tree')
    marker = repo / 'x910-ufs-overlay.json'
    if marker.exists():
        p.error('overlay already applied')
    platform = repo / 'Platforms/Samsung/gts9uPkg'
    # Capture the actual source delta, including the earlier uncommitted WinPE work.
    before = {}
    for path in [platform / 'gts9u.dsc', platform / 'Include/DXE.inc',
                 platform / 'Include/APRIORI.inc', platform / 'Drivers/ClockStubDxe/ClockStubDxe.c']:
        before[str(path.relative_to(repo))] = sha(path)
    ufs = repo / 'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if sha(ufs) != 'f8c331b8a544f9422628186b480da5eb4fbfb3ffc0682213601692289469cc9a':
        raise RuntimeError('UFSDxe patched binary does not match the X910-qualified preimage')
    msd = repo / 'Binaries/qrd8550/QcomPkg/Drivers/UsbMsdDxe/UsbMsdDxe.patched.efi'
    # Pinned QueryMaxLun: non-null arguments return count 16 (RVA 0x171c).
    # Capture full hash below as well as verifying these executable instructions.
    import pefile
    pe = pefile.PE(str(msd))
    if sha(msd) != 'f98168a0ffdac285610f9a63ef9320e1c1025c195849e45b262eb00f080a7020':
        raise RuntimeError('unknown UsbMsd binary; count semantics must be requalified')
    import capstone
    decoded = [(i.mnemonic, i.op_str) for i in capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM).disasm(pe.get_data(0x171c, 16), 0x171c)]
    if decoded[:3] != [('mov', 'w8, #0x10'), ('mov', 'x0, xzr'), ('strb', 'w8, [x1]')]:
        raise RuntimeError(f'unknown UsbMsd QueryMaxLun ABI: {decoded}')
    # Remove old build outputs in this copy only, so no absolute-path makefiles are reused.
    build = repo / 'Build/gts9uPkg'
    if build.exists():
        shutil.rmtree(build)
    app = platform / 'Applications/UfsBoot'
    app.mkdir(parents=True, exist_ok=True)
    for name in ['UfsBoot.c', 'UfsBoot.inf']:
        shutil.copy2(ROOT / 'firmware' / name, app / name)
    shutil.copy2(ROOT / 'firmware/MassStorage.c', repo / 'Silicon/Qualcomm/QcomPkg/Applications/MassStorage/MassStorage.c')
    # BaseMemoryLib is now used directly by the maintenance app.
    replace_once(repo / 'Silicon/Qualcomm/QcomPkg/Applications/MassStorage/MassStorage.inf',
                 '[LibraryClasses]\n', '[LibraryClasses]\n  BaseMemoryLib\n  MemoryAllocationLib\n')
    shutil.copy2(ROOT / 'firmware/PlatformBootOptions.c', repo / 'Silicon/Qualcomm/QcomPkg/Library/PlatformBootOptionsLib/PlatformBootOptions.c')
    dsc = platform / 'gts9u.dsc'
    with dsc.open('a') as f:
        f.write('''\n[Components]\n  Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.inf
  gts9uPkg/Applications/UfsBoot/UfsBoot.inf
  UniXNUPkg/Application/UniXNU/UniXNU.inf
  DarwinBootPkg/Driver/DarwinBoot.inf
[LibraryClasses]
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf
  FdtLib|MdePkg/Library/BaseFdtLib/BaseFdtLib.inf
''')
    vendor = '  INF Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.inf\n'
    dxe = platform / 'Include/DXE.inc'
    with dxe.open('a') as f:
        f.write('\n' + vendor + '  INF gts9uPkg/Applications/UfsBoot/UfsBoot.inf\n'
                '  INF UniXNUPkg/Application/UniXNU/UniXNU.inf\n'
                '  INF DarwinBootPkg/Driver/DarwinBoot.inf\n')
    # Explicit dispatch after the Qualcomm TZ/PMIC/ICB providers and before FAT/BDS.
    apriori = platform / 'Include/APRIORI.inc'
    replace_once(apriori, '  INF FatPkg/EnhancedFatDxe/Fat.inf\n',
                 '  INF Binaries/dm2q/QcomPkg/Drivers/TzDxe/TzDxeLA.inf\n' + vendor +
                 '  INF FatPkg/EnhancedFatDxe/Fat.inf\n')
    # Remove the second TZ entry and obsolete claims that UFS is excluded.
    text = apriori.read_text()
    occurrence = '  INF Binaries/dm2q/QcomPkg/Drivers/TzDxe/TzDxeLA.inf\n'
    first = text.index(occurrence)
    text = text[:first + len(occurrence)] + text[first + len(occurrence):].replace(occurrence, '')
    text = text.replace('  # Keep internal UFS out of the removable-storage bring-up. With inherited\n  # clocks preserved, UFSDxe reaches its controller and stops at error -5.\n',
                        '  # X910 UFS candidate: use exact-base patched Samsung controller driver.\n')
    apriori.write_text(text)
    clock = platform / 'Drivers/ClockStubDxe/ClockStubDxe.c'
    shutil.copy2(ROOT / 'firmware/UfsClockSupport.h', clock.parent / 'UfsClockSupport.h')
    replace_once(clock, 'STATIC\nBOOLEAN\nClockStubIsSdcc2Apps', '#include "UfsClockSupport.h"\n\nSTATIC\nBOOLEAN\nClockStubIsSdcc2Apps')
    replace_once(clock, '  *Id = ClockStubNameId (Name);',
                 '  *Id = ClockStubNameId (Name);\n  if (UfsClockRegister (*Id) != 0) {\n    DEBUG ((DEBUG_ERROR, "X910 UFS clock request: %a\\n", Name));\n  }')
    replace_once(clock, '  ClockStubTraceSdcc2 ("Enable enter", Id);',
                 '  if (UfsClockRegister (Id) != 0) { return UfsClockEnable (Id); }\n  ClockStubTraceSdcc2 ("Enable enter", Id);')
    replace_once(clock, '  ClockStubResetSdcc2Core ();', '  UfsClockSnapshot ();\n  ClockStubResetSdcc2Core ();')
    replace_once(clock, '  if (ClockStubIsSdcc2Ahb (Id)) {\n    *Active',
                 '  if (UfsClockRegister (Id) != 0) {\n    *Active = (BOOLEAN)((MmioRead32 (UfsClockRegister (Id)) & BIT0) != 0);\n    return EFI_SUCCESS;\n  }\n  if (ClockStubIsSdcc2Ahb (Id)) {\n    *Active')
    # Inherited frequency behavior remains experimental; log it rather than conceal it.
    replace_once(clock, '  if (!ClockStubIsSdcc2Apps (Id)) {',
                 '  if (UfsClockRegister (Id) != 0) {\n    DEBUG ((DEBUG_ERROR, "X910 UFS: requested frequency %u type=%u; retaining ABL RCG plan\\n", Frequency, Match));\n  }\n  if (!ClockStubIsSdcc2Apps (Id)) {')
    # Copy only packages used by firmware; no macOS/Xcode dependency for this step.
    package = repo / 'External/UniXNU'
    package.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.unixnu / 'package/UniXNUPkg', package / 'UniXNUPkg')
    shutil.copytree(args.unixnu / 'drivers/DarwinBoot/DarwinBootPkg', package / 'DarwinBootPkg')
    replace_once(platform / 'DeviceBuild.py', '    PackagesPath = (', '    PackagesPath = (\n        "External/UniXNU",')
    patch_partition(repo)
    # Export the complete source state of the platform and modifications against its baseline.
    evidence = ROOT / 'artifacts/source'
    evidence.mkdir(parents=True, exist_ok=True)
    shutil.copytree(platform, evidence / 'gts9uPkg', dirs_exist_ok=True)
    for sub in ['', 'Mu_Basecore', 'Binaries', 'Silicium-ACPI']:
        folder = repo / sub
        name = (sub or 'Mu-Silicium') + '.patch'
        result = subprocess.run(['git', '-C', str(folder), 'diff', '--binary'], check=True, capture_output=True)
        (evidence / name).write_bytes(result.stdout)
    record = {'status': 'hardware-untested', 'baseline': '/home/agcar/codex-gts9u-clean-20260826-484a82ad',
              'repo': str(repo), 'pre_overlay_sha256': before, 'ufs_sha256': sha(ufs),
              'usb_msd_sha256': sha(msd), 'usb_msd_slot_count': 16,
              'unixnu_commit': subprocess.check_output(['git', '-C', str(args.unixnu), 'rev-parse', 'HEAD'], text=True).strip()}
    marker.write_text(json.dumps(record, indent=2) + '\n')
    (ROOT / 'artifacts/source/overlay.json').write_text(marker.read_text())
    print(json.dumps(record, indent=2))

if __name__ == '__main__':
    main()
