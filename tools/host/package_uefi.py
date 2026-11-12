#!/usr/bin/env python3
"""Package and verify the candidate without contacting a device."""
import gzip
import os
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
WINDOWS = ROOT.parent / 'Windows ARM'
PARTITION_BYTES = 100663296

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def run(*args): subprocess.run([str(a) for a in args], check=True)

def main():
    out = ROOT / 'artifacts/uefi'
    out.mkdir(parents=True, exist_ok=True)
    stage = ROOT / 'artifacts/build'
    name = os.environ.get('X910_UEFI_NAME', 'SM-X910-UEFI-UFS-UniXNU-DEBUG-20261023-v26-quiet-storage')
    dtb = WINDOWS / 'scratch/package-kep-winapp-locator/gts9u.dtb'
    if sha(dtb) != '613b3bb7729d55d1c60aaeda348a098163b79aed1efbf24cdcc582ff0d58ccc4':
        raise RuntimeError('different DTB from the final WinPE packaging reference')
    fd = stage / 'SILICIUM_UEFI.fd'
    shim = stage / 'BootShim.bin'
    if fd.stat().st_size != 0x300000 or shim.read_bytes()[56:60] != b'ARM\x64':
        raise RuntimeError('FD size or BootShim ARM64 header mismatch')
    fv = (REPO / 'Build/gts9uPkg/DEBUG_CLANGPDB/FV/FVMAIN.Fv').read_bytes()
    expected = {
        'UFSDxe': REPO / 'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi',
        'UsbMsdDxe': REPO / 'Binaries/qrd8550/QcomPkg/Drivers/UsbMsdDxe/UsbMsdDxe.patched.efi',
        **{n: stage / (n+'.efi') for n in ['MassStorage', 'X910MassStorageReadOnly', 'X910UfsBoot', 'UniXNU', 'DarwinBoot', 'PartitionDxe', 'ClockDxe', 'X910NativeClockProbe', 'BdsDxe', 'BootManagerMenuApp']}
    }
    embedded = {}
    # Confirm the excluded drivers are absent from the actual firmware volume.
    excluded = [REPO/'Binaries/dm2q/QcomPkg/Drivers/RscDxe/RscDxe.efi',
                REPO/'Build/gts9uPkg/DEBUG_CLANGPDB/AARCH64/StorageProbeDxe.efi']
    for path in excluded:
        if path.exists() and path.read_bytes() in fv:
            raise RuntimeError(f'excluded driver is still embedded: {path.name}')
    board = REPO/'Platforms/Samsung/gts9uPkg'
    if 'PlatformBootManagerLib|gts9uPkg/Library/BringupBootManagerLib/BootManagerLib.inf' not in (board/'gts9u.dsc').read_text():
        raise RuntimeError('board-owned bringup menu library missing')
    policy = (board/'Library/BringupBootManagerLib/NativeBoot.h').read_text()
    if 'X910LaunchNativeFv (&UniXnu, NULL)' not in policy or 'X910NativeBoot (Maintenance);' not in (board/'Library/BringupBootManagerLib/BootManager.c').read_text():
        raise RuntimeError('native UniXNU boot policy missing')
    if 'PreviousOwner = X910SetFrameBufferUiOwner' not in policy:
        raise RuntimeError('native UI framebuffer ownership missing')
    if 'PcdFrameBufferSerialLogBase|0xA7605000' not in (board/'gts9u.dsc').read_text() or 'PcdFrameBufferSerialLogBase|0\n' in (board/'gts9u.dsc').read_text():
        raise RuntimeError('shared log buffer disabled')
    serial = REPO/'Silicon/Silicium/SiliciumPkg/Library/FrameBufferSerialPortLib'
    if 'if (X910FrameBufferUiOwned ()) { return NumberOfBytes; }' not in (serial/'FrameBufferSerialPortLib.c').read_text():
        raise RuntimeError('serial sink still draws over UI')
    for folder in [serial,board/'Library/BringupBootManagerLib']:
        if sha(folder/'FrameBufferUiControl.h') != sha(ROOT/'firmware/FrameBufferUiControl.h'):
            raise RuntimeError('UI ownership header not synchronized')
    for folder in [board/'Applications/NativeUefiMenu',REPO/'External/UniXNU/UniXNUPkg/Library/UniXNULib',REPO/'Silicon/Qualcomm/QcomPkg/Applications/MassStorage']:
        if sha(folder/'NativeMenuKeys.h') != sha(ROOT/'firmware/NativeMenuKeys.h'):
            raise RuntimeError('Power key header not synchronized')
    for include in ['gts9u.dsc', 'Include/DXE.inc', 'Include/APRIORI.inc']:
        if 'ClockStubDxe.inf' in (REPO/'Platforms/Samsung/gts9uPkg'/include).read_text():
            raise RuntimeError('native candidate still includes the stub Clock provider')
    stale_stub = REPO/'Build/gts9uPkg/DEBUG_CLANGPDB/AARCH64/ClockStubDxe.efi'
    if stale_stub.exists() and stale_stub.read_bytes() in fv:
        raise RuntimeError('stale ClockStub binary present in native candidate FV')
    for module, path in expected.items():
        data = path.read_bytes()
        if data not in fv:
            raise RuntimeError(f'{module} output not found byte-for-byte in uncompressed FV')
        if module == 'BdsDxe' and b'X910 native boot: starting native UniXNU' not in data:
            raise RuntimeError('BdsDxe did not link the board-owned bringup menu library')
        if module == 'X910UfsBoot' and 'X910-REPORT-ONLY'.encode('utf-16-le') not in data:
            raise RuntimeError(f'{module} lacks the exact report-only mode marker')
        if module == 'X910UfsBoot' and b'X910 boot: storage-only bindings returned' not in data:
            raise RuntimeError('storage-only binding build marker missing')
        if module == 'X910UfsBoot' and (b'X910 storage: pass=' in data or 'UFS storage pass'.encode('utf-16-le') in data):
            raise RuntimeError('repetitive storage traces remain')
        if module == 'BdsDxe' and ('X910-DISCOVER-ONLY'.encode('utf-16-le') not in data or 'X910 boot / maintenance'.encode('utf-16-le') in data):
            raise RuntimeError('BDS still has the provisional menu or lacks discovery mode')
        if module == 'UniXNU' and b'X910 native key:' not in data:
            raise RuntimeError('UniXNU key diagnostics missing')
        if module == 'BootManagerMenuApp' and b'X910 native UEFI: existing consoles and storage only' not in data:
            raise RuntimeError('native UEFI menu fixes missing')
        if module == 'X910MassStorageReadOnly' and 'X910 UFS USB READ-ONLY PROBE'.encode('utf-16-le') not in data:
            raise RuntimeError('read-only probe build marker missing')
        if module == 'X910MassStorageReadOnly' and b'holding live RO proxies after cleanup error' not in data:
            raise RuntimeError('RO app must not return while backend proxy references remain')
        embedded[module] = sha(path)
    # Deterministic gzip then exact DTB, like the existing Samsung v4 chain.
    kernel = stage / 'kernel.gz-dtb'
    raw = shim.read_bytes() + fd.read_bytes()
    kernel.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0) + dtb.read_bytes())
    logical = out / (name+'-logical.img')
    run(sys.executable, REPO / 'Resources/Scripts/mkbootimg.py', '--header_version', '4',
        '--kernel', kernel, '--os_version', '13.0.0', '--os_patch_level', '2025-07', '--output', logical)
    image = out / (name+'-boot.img')
    shutil.copyfile(logical, image)
    avb = WINDOWS / 'sources/android-avb/avbtool.py'
    run(sys.executable, avb, 'add_hash_footer', '--image', image, '--partition_name', 'boot',
        '--partition_size', PARTITION_BYTES, '--salt', sha(logical))
    # avbtool resolves the descriptor partition name as a sibling boot.img.
    with tempfile.TemporaryDirectory(prefix='x910-avb-') as tmp:
        check = Path(tmp) / 'boot.img'
        shutil.copyfile(image, check)
        run(sys.executable, avb, 'verify_image', '--image', check)
    data = image.read_bytes()
    if len(data) != PARTITION_BYTES or data[:8] != b'ANDROID!':
        raise RuntimeError('partition/container size mismatch')
    kernel_bytes, ramdisk_bytes = struct.unpack_from('<II', data, 8)
    header_size = struct.unpack_from('<I', data, 20)[0]
    version = struct.unpack_from('<I', data, 40)[0]
    if (header_size, version, ramdisk_bytes) != (1584, 4, 0):
        raise RuntimeError('Samsung v4 / empty ramdisk contract changed')
    packed = data[4096:4096+kernel_bytes]
    inflater = zlib.decompressobj(16+zlib.MAX_WBITS)
    if inflater.decompress(packed) != raw or not inflater.eof or inflater.unused_data != dtb.read_bytes():
        raise RuntimeError('gzip+shim+firmware+DTB roundtrip mismatch')
    # Odin-compatible uncompressed ustar with exactly boot.img. No PIT/repartition.
    tar = out / (name+'-AP.tar')
    with tarfile.open(tar, 'w', format=tarfile.USTAR_FORMAT) as archive:
        info = tarfile.TarInfo('boot.img'); info.size = len(data); info.mtime = 0
        import io
        archive.addfile(info, io.BytesIO(data))
    with tarfile.open(tar, 'r:') as archive:
        if archive.getnames() != ['boot.img'] or hashlib.sha256(archive.extractfile('boot.img').read()).hexdigest() != sha(image):
            raise RuntimeError('Odin tar roundtrip mismatch')
    source = ROOT / 'artifacts/source'
    overlay = json.loads((REPO/'x910-ufs-overlay.json').read_text())
    overlay['ufs_sha256'] = embedded['UFSDxe']
    overlay['ufs_post_link'] = 'v2: restore original BL 0x11e4c at RVA 0x12310; tools/patch_ufs_post_link.py'
    overlay['ufs_diagnostics'] = 'v3: trace UIC command/args, HCS, IS, HCE on error; preserve original failure handling'
    overlay['ufs_post_link'] = 'v4: TX_FSM state probe, conditional Hibern8 exit, state recheck and <=3 transient peer attempts; tools/patch_ufs_link_resume.py'
    overlay['ufs_device_refclk'] = 'v5: HW4/5 CFG1 bit26 enable/readback, 10us stabilization if newly enabled, RCG snapshots; tools/patch_ufs_refclk.py'
    overlay['ufs_peer_queue_guard'] = 'v11: bound peer-UIC doorbell drain to 100000 polls; log DB/TMDB/RSR and timeout HCS/HCE; never clear queues; capability entry/return trace'
    overlay['ufs_queue_handoff'] = 'v12: idle check, stop/readback with <=10000 polls, idle recheck, validate/install/readback 64-bit DMA bases; original UTRL restart; HBA/power/UIC stage traces'
    overlay['ufs_io_trace'] = 'v13: 25 ABI-preserving pre-call stubs across open, attributes, NOP/query preparation, descriptor serialization, cache maintenance, submit and completion wait; no original callee/result skipped'
    overlay['ufs_smmu_snapshot'] = 'v14 historical diagnostic, replaced by v15 unique-stream gate; v14 observed duplicate SID 0x60 at SMR0 and SMR8'
    overlay['ufs_unique_stream'] = 'v15: exact ID0/ID1/CR0 and SMR0/8/S2CR pins, idle queues, full overlap scan; clear only SMR0 VALID, verify readback, retain SMR8, resume original DMA; reject mismatches'
    overlay['ufs_quiet_trace'] = 'v16: restore 24 native hot-path calls; unique SID guard remains on every submit; success logs only when retiring duplicate SMR0, failure logs retained'
    overlay['v17_storage_clock'] = 'idle queues required only when changing SMR0; concurrent submissions allowed with unique verified mapping; stage/value on reject; five preserving RSC Clock call traces'
    overlay['v20_direct_report'] = 'board BDS directly LoadImage/StartImage of FV diagnostic with exact report-only load option; no BootManagerMenuApp, boot option ReadyToBoot events, filesystem OS launch or maintenance; display raw UFS primary/backup reads and CRC32, hold report'
    overlay['v21_readonly_usb'] = 'direct automatic RO FV application with distinct GUID; all writes blocked by per-LUN BlockIo proxies, six/eight present LUNs mapped densely; no keyboard required; preserve loaded probe image on errors to keep proxy references alive'
    overlay['v22_normal_boot'] = 'normal UFS loader automatic; recursive storage connection only on whole UFS handles; FV manual menu after loader returns; MSD RO/RW require user selection and Enter; RO wrapper holds on surviving assignments to prevent CoreStartImage automatic unload'
    overlay['v23_storage_only'] = 'replace ConnectController (which probes all bindings) with direct Supported/Start for exact FV identities DiskIoDxe, PartitionDxe, Fat, in four bounded passes; only present UFS BlockIo handles; no USB bindings; reject missing or ambiguous driver identities; physical test pending'
    overlay['v24_native_menus'] = 'UFS discovery-only then native UniXNU app, no provisional UI; native UEFI maintenance on return or firmware hotkey; native UEFI menu keeps consoles and avoids ConnectAll/refresh/reconnect; FV actions launched directly; shared confirmation key normalization and raw key logs; native fallback waits without countdown; no Apple payload installed'
    overlay['v25_power_quiet_ui'] = 'observed X910 Power scan 0x80 normalized to Enter in native menus and maintenance; framebuffer serial bytes retained in existing 32KiB reserved RAM while UI owns screen; shared reserved-header bit covers native SerialPort Lib shim and source debug libraries; ownership restored on app return and reset at BDS boot start; no GPT or Apple payload writes'
    overlay['v26_quiet_storage'] = 'v25 native UniXNU/UEFI UI and Power confirmed by user; remove successful per-handle/pass storage traces and counters, retain actual missing-binding/probe/start errors; callback selection and order unchanged'
    if (stage/'UfsKeepAwake.json').exists() and embedded['UFSDxe'] == json.loads((stage/'UfsKeepAwake.json').read_text())['output_sha256']:
        overlay['v27_keep_ufs_awake'] = 'UFSDxe ExitBootServices handler always takes its existing OsTypeString==WP path: LUN cache sync, no START STOP UNIT POWERDOWN/close/power-off at hand-off; tools/patch_v27_keep_ufs_awake.py'
    overlay['v19_slot_reuse'] = 'allow invalid or unrelated SMR0 reuse without pinning S2CR0; retire only exact original duplicate with S2CR0=0; bounded pre/post overlap scans; recheck ownership and queues after logging; no foreign mapping writes'
    overlay['v18_menu'] = 'X910-owned PlatformBootManagerLib always opens menu; RscDxe omitted while native power-domain activation is unresolved; legacy periodic StorageProbeDxe omitted; native UFS/Clock unchanged from v17'
    overlay['clock_provider'] = 'v10: native ClockDxe with v9 traces; omit only display RSCC AHB from initial DCD enable-dependency list, preserving inherited display state; no changes to EnableClock methods or UFS requests'
    overlay['usb_msd_sha256'] = embedded['UsbMsdDxe']
    overlay['usb_msd_binary'] = 'Binaries/qrd8550/QcomPkg/Drivers/UsbMsdDxe/UsbMsdDxe.patched.efi'
    overlay['partition_discovery'] = 'source PartitionDxe; GPT repair disabled'
    (REPO/'x910-ufs-overlay.json').write_text(json.dumps(overlay, indent=2)+'\n')
    (source/'overlay.json').write_text(json.dumps(overlay, indent=2)+'\n')
    for name in ['ClockTrace.S','ClockTrace.json','ClockTrace.bin','ClockDisplayTakeover.json','UfsPeerQueueGuard.bin','UfsPeerQueueGuard.json','UfsQueueHandoff.bin','UfsQueueHandoff.json','UfsIoTrace.S','UfsIoTrace.bin','UfsIoTrace.json','UfsSmmuSnapshot.bin','UfsSmmuSnapshot.json','UfsSmmuUniqueStream.bin','UfsSmmuUniqueStream.json','UfsSmmuUniqueQuiet.bin','UfsSmmuUniqueQuiet.json','UFSDxe-v17.bin','ClockDxe-v17.bin','ClockRscTrace.S','ClockRscTrace.json','V17StorageClock.json','UfsSmmuReusableSlot.bin','UfsSmmuReusableSlot.json']:
        shutil.copy2(stage/name, source/name)
    shutil.copytree(REPO / 'Platforms/Samsung/gts9uPkg', source / 'gts9uPkg', dirs_exist_ok=True)
    # UniXNU is an untracked imported source tree, so git diff cannot export it.
    native = source/'UniXNU-native-menu'
    native.mkdir(exist_ok=True)
    for name in ['Config.c','Menu.c','NativeMenuKeys.h']:
        shutil.copy2(REPO/'External/UniXNU/UniXNUPkg/Library/UniXNULib'/name,native/name)
    shutil.copytree(serial,source/'FrameBufferSerialPortLib',dirs_exist_ok=True)
    for sub in ['', 'Mu_Basecore', 'Binaries', 'Silicium-ACPI']:
        diff = subprocess.check_output(['git', '-C', str(REPO/sub), 'diff', '--binary'])
        (source / ((sub or 'Mu-Silicium')+'.patch')).write_bytes(diff)
    sources = {}
    for path in sorted((ROOT/'firmware').glob('*')):
        if path.is_file(): sources[str(path.relative_to(ROOT))] = sha(path)
    shas = {p.name: sha(p) for p in [logical, image, tar, fd, shim, dtb]}
    record = {'status': 'built-and-structurally-verified; NOT hardware-tested',
              'model': 'SM-X910 only', 'firmware_reference': 'X910XXS5CYG1',
              'android_header': version, 'partition_bytes': PARTITION_BYTES,
              'ramdisk_bytes': ramdisk_bytes, 'embedded_modules_sha256': embedded,
              'sha256': shas, 'source_sha256': sources,
              'limitations': ['v26 removes repeated storage traces; v25 native menus and Power confirmed working by user. No new hardware behavior introduced. Native MSD still lacks USB FN IO; RSC remains omitted. No X910 Apple kernel/ADT/root filesystem or dedicated ESP installed',
                              'v13 stops at the first DMA doorbell boundary; reset history advanced from RWC364 to RWC373 with SMMU_FAULT entries, but no stream/fault address has been attributed yet',
                              'Underlying display rail vote path remains unresolved; later explicit display requests could hit the same failure',
                              'Trace stubs add logging/timing overhead; hardware behavior and display continuity require physical testing',
                              'USB device role/PHY/Type-C must be tested; WinPE USB host success is insufficient',
                              'no X910 XNU kernel, ADT, IPSW payload or userdata image included']}
    (out/'manifest.json').write_text(json.dumps(record, indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in [logical, image, tar]))
    print(json.dumps(record, indent=2))

if __name__ == '__main__': main()
