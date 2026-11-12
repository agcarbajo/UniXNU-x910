"""Physical X910 candidate: sheng-security kernel, trust cache delivered, with a
6-second PSCI reset gated on reaching launchd launch with the trust cache loaded.

The gate branches the `bl _load_init_program` call site in bsdinit_task into a
code cave. The cave resets only if the static trust cache loaded and the crypto
provider/PRNG are ready (APFS is already mounted by this point). If any check
fails it performs the displaced call and returns to normal flow, so nothing is
faked and a genuine panic still renders. No Apple executable byte is modified.
"""
from pathlib import Path
import hashlib
import json
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho, backed_offset
from inspect_xnu_candidate import inspect

AMFI_EARLY_INIT_VA = 0xfffffff005ab4ae0
CAVE = 0xfffffff0073f9500
CALL_SITE = 0xfffffff0076b6c98        # bl _load_init_program in _bsdinit_task
RETURN_SITE = 0xfffffff0076b6c9c      # instruction after the call
LOAD_INIT_PROGRAM = 0xfffffff0076e1084


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    native = ROOT / 'artifacts/xnu-source-sheng-security/kernel.macho'
    out = ROOT / 'artifacts/xnu-apfs-trustcache-gated'
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(native.with_name('manifest.json').read_text())
    names = {p[2]: int(p[0], 16) for line in subprocess.check_output(['llvm-nm-22', '--defined-only', native], text=True).splitlines() if len(p := line.split()) == 3}
    data = bytearray(native.read_bytes())
    if sha(data) != manifest['kernel_sha256']:
        raise ValueError('Source kernel changed')
    image = macho(data)

    # 1. Select the original prelinked Apple crypto provider (RET the source init).
    provider_offset = backed_offset(image['segments'], names['_source_corecrypto14_bootstrap'], 4, len(data))
    if data[provider_offset:provider_offset + 4] != bytes.fromhex('ff8300d1'):
        raise ValueError('Expected pinned source-provider initializer prologue')
    data[provider_offset:provider_offset + 4] = bytes.fromhex('c0035fd6')

    # 2. Redirect the load_init_program call site into the cave.
    site_at = backed_offset(image['segments'], CALL_SITE, 4, len(data))
    expected = 0x94000000 | (((LOAD_INIT_PROGRAM - CALL_SITE) // 4) & 0x3ffffff)
    if struct.unpack_from('<I', data, site_at)[0] != expected:
        raise ValueError('Call site is not bl _load_init_program')
    struct.pack_into('<I', data, site_at, 0x14000000 | (((CAVE - CALL_SITE) // 4) & 0x3ffffff))

    # 3. Assemble and place the gate stub in the verified NOP cave.
    asm = f'''.text
.global _start
_start:
  adrp x8, tc_loaded
  ldrb w8, [x8, :lo12:tc_loaded]
  cbz w8, fallthrough
  adrp x8, crypto_init
  ldr w8, [x8, :lo12:crypto_init]
  cbz w8, fallthrough
  adrp x8, prng_ready
  ldr w8, [x8, :lo12:prng_ready]
  cbz w8, fallthrough
  mrs x1, cntpct_el0
  ldr x2, deadline
  add x2, x1, x2
wait:
  isb
  mrs x1, cntpct_el0
  cmp x1, x2
  b.lo wait
  mov w0, #9
  movk w0, #0x8400, lsl #16
  mov x1, xzr
  mov x2, xzr
  mov x3, xzr
  smc #0
fallthrough:
  stp x29, x30, [sp, #-16]!
  bl load_init_program
  ldp x29, x30, [sp], #16
  b return_site
.balign 8
deadline: .quad 115200000
'''
    (out / 'gate.S').write_text(asm)
    subprocess.run(['clang-22', '--target=aarch64-none-elf', '-c', out / 'gate.S', '-o', out / 'gate.o'], check=True)
    subprocess.run(['ld.lld-22', f'-Ttext={CAVE:#x}', '--entry=_start',
                    f"--defsym=tc_loaded={names['_trust_cache_static_loaded']:#x}",
                    f"--defsym=crypto_init={names['_crypto_init']:#x}",
                    f"--defsym=prng_ready={names['_prng_ready']:#x}",
                    f"--defsym=load_init_program={LOAD_INIT_PROGRAM:#x}",
                    f"--defsym=return_site={RETURN_SITE:#x}",
                    out / 'gate.o', '-o', out / 'gate.elf'], check=True)
    subprocess.run(['llvm-objcopy-22', '-O', 'binary', out / 'gate.elf', out / 'gate.bin'], check=True)
    gate = (out / 'gate.bin').read_bytes()
    cave_at = backed_offset(image['segments'], CAVE, len(gate), len(data))
    if len(gate) > 0xa00 or any(data[cave_at:cave_at + len(gate)][i] not in (0x00,) and struct.unpack_from('<I', data, cave_at + (i & ~3))[0] not in (0, 0xd503201f) for i in range(0, len(gate), 4)):
        raise ValueError('Gate does not fit the verified NOP cave')
    data[cave_at:cave_at + len(gate)] = gate

    gated = out / 'kernel.native-gated.macho'
    gated.write_bytes(data)
    sealer = ROOT / 'sources/UniXNU/scripts/seal-source-crypto-kernel.py'
    subprocess.run([sys.executable, sealer, gated], check=True)

    # 4. Prelink the Apple components (identical closure to the QEMU candidate).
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
                    '--early-security-init', f'com.apple.driver.AppleMobileFileIntegrity={AMFI_EARLY_INIT_VA:#x}',
                    '--slide=-0x1000000', '--output', kernel], check=True)
    subprocess.run([sys.executable, sealer, kernel], check=True)

    final = kernel.read_bytes()
    fimage = macho(final)
    report = json.loads(kernel.with_suffix('.json').read_text())
    for module, digest in report['original_executable_sha256'].items():
        extent = next(e for e in report['extents'] if e['module'] == module and e['segment'] == '__TEXT_EXEC')
        at = backed_offset(fimage['segments'], extent['va'], extent['size'], len(final))
        if sha(final[at:at + extent['size']]) != digest:
            raise ValueError('Original component executable changed: ' + module)

    # 5. ADT (owned-dram + RAMDisk + TrustCache) and the real static trust cache.
    from prepare_ramdisk_root_adt import decode, add_ramdisk, add_memory_map_placeholder
    from make_x910_bootstrap_adt import node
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
    from prepare_ramdisk_root_adt import set_chosen_property
    adt = set_chosen_property(adt, 'amfi-only-platform-code', struct.pack('<I', 1))
    (out / 'kernel.macho.adt').write_bytes(adt)

    geometry = inspect(final)
    (out / 'validation.json').write_text(json.dumps(geometry, indent=2) + '\n')
    subprocess.run([sys.executable, ROOT / 'tools/build_trustcache_sidecar.py',
                    '--modules', 'static', '--output', out / 'kernel.macho.trustcache'], check=True)
    bundle = (out / 'kernel.macho.trustcache').read_bytes()
    disk = ROOT / 'artifacts/xnu-ipados17-inputs/ipsw/21H461/restore-apfs.img'
    if sha(disk.read_bytes()) != 'aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05':
        raise ValueError('Restore volume hash mismatch')
    shutil.copyfile(disk, out / 'restore-apfs.img')

    manifest.update(kernel_sha256=sha(final), adt_sha256=sha(adt), requires_loader_owned_dram=True,
                    prelink=True, crypto_provider='original Apple corecrypto', reset_probe_installed=True,
                    reset_gate=dict(site='_bsdinit_task bl _load_init_program', requires=['trust_cache_static_loaded', 'crypto_init', 'prng_ready'], delay_seconds=6),
                    trust_cache_runtime=True, native_cs_hash_cache=True, dt_panic_region=True,
                    trustcache_sidecar_sha256=sha(bundle), trustcache_module='static (044-76040, v2, 2478)',
                    original_apple_executable_unchanged=True, apple_kernelcache_sha256=sha(cache.read_bytes()),
                    loader_span_bytes=geometry['span_bytes'], ramdisk_sha256=sha(disk.read_bytes()),
                    ramdisk_bytes=disk.stat().st_size, restore_volume=True, main_ipados_system=False,
                    apple_userland_executed=False,
                    kind='Sheng-security APFS/AMFI gated candidate: reset on trust-cache-loaded launchd launch; EL0 unproven on hardware')
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({k: manifest[k] for k in ('kernel_sha256', 'adt_sha256', 'trustcache_sidecar_sha256', 'loader_span_bytes', 'reset_gate')}, indent=2))


if __name__ == '__main__':
    main()
