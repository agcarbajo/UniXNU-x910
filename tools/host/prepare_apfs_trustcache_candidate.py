"""Prelink Apple APFS/AMFI on the sheng-security source kernel and deliver the
real static trust cache. No forced reset: for QEMU observation of launchd exec.

The source kernel is built with CONFIG_XNU_TRUST_CACHE_RUNTIME,
CONFIG_XNU_NATIVE_CS_HASH_CACHE and CONFIG_XNU_DT_PANIC_REGION, so the trust
cache runtime and 4K CodeDirectory hash cache are compiled in (not patched) and
no BCM2837 panic-buffer access occurs. This tool keeps every original Apple byte
intact, selects the original prelinked crypto provider, and adds only the
standard /chosen/memory-map placeholders (RAMDisk + TrustCache) DarwinBoot fills.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho, backed_offset
from inspect_xnu_candidate import inspect

AMFI_EARLY_INIT_VA = 0xfffffff005ab4ae0  # original kernelcache VA of the AMFI initializer (pinned)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, default=ROOT / 'artifacts/xnu-source-sheng-security/kernel.macho',
                        help='Source kernel directory base (expects a sibling manifest.json)')
    parser.add_argument('--out', type=Path, default=ROOT / 'artifacts/xnu-apfs-trustcache-candidate')
    parser.add_argument('--pmgr', action='store_true', help='Require the source PMGR provider and original ApplePMGR')
    parser.add_argument('--native-pan', action='store_true', help='Require compiled PAN control in both copyin and copyout')
    parser.add_argument('--native-aes', action='store_true', help='Require compiled AES and source selection of prelinked crypto')
    parser.add_argument('--sandbox', action='store_true', help='Include the original Apple Sandbox security extension')
    parser.add_argument('--display', action='store_true', help='Include original IOMobileGraphicsFamily and its dependencies')
    parser.add_argument('--hid', action='store_true', help='Include original IOHIDFamily and IOHIDEventDriver for the touch digitizer')
    parser.add_argument('--gpu', action='store_true',
                        help='Include original IOGPUFamily and IOSurface (the parent of the staged NativeAdreno accelerator, as sheng prelinks)')
    cli = parser.parse_args()
    native = cli.native
    out = cli.out
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(native.with_name('manifest.json').read_text())
    data = bytearray(native.read_bytes())
    if sha(data) != manifest['kernel_sha256']:
        raise ValueError('Source kernel changed')
    names = {p[2]: int(p[0], 16) for line in subprocess.check_output(['llvm-nm-22', '--defined-only', native], text=True).splitlines() if len(p := line.split()) == 3}
    if cli.pmgr:
        for name in ('_sheng_pmgr_run', '_sheng_pmgr_checkpoint', '_sheng_pmgr_observation'):
            if name not in names:
                raise ValueError('Source PMGR implementation missing: ' + name)
    if cli.native_pan:
        for function in ('_copyin', '_copyout'):
            disasm = subprocess.check_output(['llvm-objdump-22', '-d', '--no-show-raw-insn',
                f'--start-address={names[function]:#x}', f'--stop-address={names[function]+0x300:#x}', native], text=True)
            # Limit the evidence to this exact function, not the next function.
            body = disasm.split(f'<{function}>:', 1)[1]
            body = re.split(r'\n[0-9a-f]+ <', body, maxsplit=1)[0]
            if len(re.findall(r'\bmsr\s+PAN,', body, re.I)) < 2 or not re.search(r'\bmrs\s+\w+,\s*PAN', body, re.I):
                raise ValueError('Compiled PAN enable/disable/assert contract missing in ' + function)

    # Select the original prelinked Apple crypto provider: RET the source-only
    # EARLY_BOOT initializer so it does not run a second time. Apple code/POST
    # unchanged. Same selection the mount/amfi candidates use.
    image = macho(data)
    if cli.native_aes:
        for symbol in ('_native_aes_kat_status', '_native_aes_registered', '__ZTV9NativeAES'):
            if symbol not in names:
                raise ValueError('Native AES missing: ' + symbol)
        # This build selects prelinked crypto in the source profile itself.
        # Never silently RET an initializer for this profile.
        config = manifest['ci_report']
        if '_source_corecrypto14_bootstrap' in names:
            raise ValueError('AES profile must omit the source-only crypto initializer')
    else:
        provider = names['_source_corecrypto14_bootstrap']
        provider_offset = backed_offset(image['segments'], provider, 4, len(data))
        if data[provider_offset:provider_offset + 4] != bytes.fromhex('ff8300d1'):
            raise ValueError('Expected pinned source-provider initializer prologue')
        data[provider_offset:provider_offset + 4] = bytes.fromhex('c0035fd6')
    gated = out / 'kernel.native-gated.macho'
    gated.write_bytes(data)
    sealer = ROOT / 'sources/UniXNU/scripts/seal-source-crypto-kernel.py'
    if not cli.native_aes:
        subprocess.run([sys.executable, sealer, gated], check=True)

    cache = ROOT / 'artifacts/xnu-ipados17-inputs/ipsw/21H461/kernelcache.decompressed'
    if sha(cache.read_bytes()) != 'f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7':
        raise ValueError('Apple kernelcache pin mismatch')
    kernel = out / 'kernel.macho'
    subprocess.run([sys.executable, ROOT / 'sources/UniXNU/kits/NativePrelink/emit_prelink.py',
                    '--kernel', gated, '--prelinked', cache,
                    '--root', 'com.apple.filesystems.apfs',
                    '--root', 'com.apple.AppleFSCompression.AppleFSCompressionTypeZlib',
                    '--root', 'com.apple.kec.Compression',
                    '--root', 'com.apple.driver.AppleMobileFileIntegrity',
                    *(['--root', 'com.apple.driver.ApplePMGR'] if cli.pmgr else []),
                    *(['--root', 'com.apple.security.sandbox'] if cli.sandbox else []),
                    *(['--root', 'com.apple.iokit.IOMobileGraphicsFamily'] if cli.display else []),
                    *(['--root', 'com.apple.iokit.IOGPUFamily', '--root', 'com.apple.iokit.IOSurface'] if cli.gpu else []),
                    *(['--root', 'com.apple.iokit.IOHIDFamily', '--root', 'com.apple.iokit.IOHIDEventDriver'] if cli.hid else []),
                    '--early-security-init', f'com.apple.driver.AppleMobileFileIntegrity={AMFI_EARLY_INIT_VA:#x}',
                    '--slide=-0x1000000', '--output', kernel], check=True)
    if not cli.native_aes:
        subprocess.run([sys.executable, sealer, kernel], check=True)

    final = kernel.read_bytes()
    image = macho(final)
    report = json.loads(kernel.with_suffix('.json').read_text())
    for module, digest in report['original_executable_sha256'].items():
        extent = next(e for e in report['extents'] if e['module'] == module and e['segment'] == '__TEXT_EXEC')
        at = backed_offset(image['segments'], extent['va'], extent['size'], len(final))
        if sha(final[at:at + extent['size']]) != digest:
            raise ValueError('Original component executable changed: ' + module)
    report['candidate_sha256'] = sha(final)
    kernel.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')

    # ADT: reviewed owned-memory tree + RAMDisk (md0 restore volume) + TrustCache.
    from prepare_ramdisk_root_adt import decode, add_ramdisk, add_memory_map_placeholder, set_chosen_property
    from make_x910_bootstrap_adt import node
    import struct
    adt = (ROOT / 'artifacts/xnu-owned-dram/kernel.macho.adt').read_bytes()
    tree = decode(adt)
    chosen = next(c for c in tree[1] if dict(c[0]).get('name') == b'chosen\0')
    existing = [v for k, v in chosen[0] if k == 'crypto-hash-method']
    if existing and existing != [b'sha2-384\0']:
        raise ValueError('Wrong crypto hash method')
    if not existing:
        chosen[0].append(('crypto-hash-method', b'sha2-384\0'))
    def encode(item):
        props, children = item
        return node(dict(props)['name'][:-1].decode(), [(k, v) for k, v in props if k != 'name'], [encode(c) for c in children])
    adt = add_ramdisk(encode(tree))
    adt = add_memory_map_placeholder(adt, 'TrustCache')
    # AMFI policy contract (the j120ap DT declares /chosen/amfi-only-platform-code;
    # original AMFI panics at AppleMobileFileIntegrity.cpp:5026 without it). 1 keeps
    # AMFI in its platform-code-only policy: stricter, no signature check disabled.
    adt = set_chosen_property(adt, 'amfi-only-platform-code', struct.pack('<I', 1))
    (out / 'kernel.macho.adt').write_bytes(adt)

    geometry = inspect(final)
    (out / 'validation.json').write_text(json.dumps(geometry, indent=2) + '\n')

    # Static trust cache sidecar (real IPSW v2 StaticTrustCache), plus restore volume.
    subprocess.run([sys.executable, ROOT / 'tools/build_trustcache_sidecar.py',
                    '--modules', 'static', '--output', out / 'kernel.macho.trustcache'], check=True)
    bundle = (out / 'kernel.macho.trustcache').read_bytes()
    disk = ROOT / 'artifacts/xnu-ipados17-inputs/ipsw/21H461/restore-apfs.img'
    if sha(disk.read_bytes()) != 'aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05':
        raise ValueError('Restore volume hash mismatch')
    shutil.copyfile(disk, out / 'restore-apfs.img')

    manifest.update(kernel_sha256=sha(final), adt_sha256=sha(adt), requires_loader_owned_dram=True,
                    prelink=True, crypto_provider='original Apple corecrypto', source_provider_initializer_selected=False,
                    original_crypto_post_unchanged=True, prelink_report='kernel.json',
                    trust_cache_runtime=True, native_cs_hash_cache=True, dt_panic_region=True,
                    sheng_pmgr=cli.pmgr, functional_power_backend=False,
                    native_pan=cli.native_pan, native_aes=cli.native_aes, original_sandbox=cli.sandbox,
                    trustcache_sidecar_sha256=sha(bundle), trustcache_module='static (044-76040, v2, 2478)',
                    original_apple_executable_unchanged=True, apple_kernelcache_sha256=sha(cache.read_bytes()),
                    loader_span_bytes=geometry['span_bytes'], ramdisk_sha256=sha(disk.read_bytes()),
                    ramdisk_bytes=disk.stat().st_size, restore_volume=True, main_ipados_system=False,
                    apfs_registered_observed=False, filesystem_mounted=False, apple_userland_executed=False,
                    kind='Sheng-style APFS/AMFI candidate with trust cache runtime; launchd exec unproven')
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({k: manifest[k] for k in ('kernel_sha256', 'adt_sha256', 'trustcache_sidecar_sha256', 'loader_span_bytes')}, indent=2))


if __name__ == '__main__':
    main()
