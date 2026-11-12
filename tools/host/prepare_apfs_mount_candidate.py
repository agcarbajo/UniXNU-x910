"""Prelink pinned Apple APFS; reset only after successful root mounting."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho,backed_offset
from inspect_xnu_candidate import inspect


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    native=ROOT/'artifacts/xnu-apfs-mount-native/kernel.macho'
    out=ROOT/'artifacts/xnu-apfs-mount-checkpoint';out.mkdir(exist_ok=True)
    manifest=json.loads(native.with_name('manifest.json').read_text())
    data=bytearray(native.read_bytes())
    if sha(data)!=manifest['kernel_sha256'] or manifest['reset_after']!='_vfs_mountroot':
        raise ValueError('Qualified native candidate changed')
    names={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm-22','--defined-only',native],text=True).splitlines() if len(p:=line.split())==3}
    # Root profile uses the original prelinked Apple provider. Do not run
    # the source-only EARLY_BOOT initializer a second time. Original Apple
    # code and POST remain unchanged; bootstrap-only images stay untouched.
    provider=names['_source_corecrypto14_bootstrap']
    image=macho(data);provider_offset=backed_offset(image['segments'],provider,4,len(data))
    if data[provider_offset:provider_offset+4]!=bytes.fromhex('ff8300d1'):
        raise ValueError('Expected pinned source-provider initializer prologue')
    data[provider_offset:provider_offset+4]=bytes.fromhex('c0035fd6')
    cave=0xfffffff0073f9500
    image=macho(data);offset=backed_offset(image['segments'],cave,192,len(data))
    site=0xfffffff0076b6884
    site_at=backed_offset(image['segments'],site,4,len(data))
    old=0x14000000|(((0xfffffff0073f9560-site)//4)&0x3ffffff)
    if struct.unpack_from('<I',data,site_at)[0]!=old:raise ValueError('Expected checked IOKitBSDInit branch')
    struct.pack_into('<I',data,site_at,0x14000000|(((cave-site)//4)&0x3ffffff))
    original=(ROOT/'artifacts/xnu-macos/download/q2q-xnu-source-5/kernel.source.arm64.macho').read_bytes()
    entry_at=backed_offset(image['segments'],0xfffffff0073f9488,4,len(data))
    if struct.unpack_from('<I',data,entry_at)[0]!=0x1400001e:raise ValueError('Expected blue entry branch')
    data[entry_at:entry_at+4]=original[entry_at:entry_at+4]

    asm=f'''.text
.global _start
_start:
  bl checkpoint
  cbnz w0, fail
  adrp x8, status
  ldr w8, [x8, :lo12:status]
  cbnz w8, fail
  adrp x8, crypto_init
  ldr w8, [x8, :lo12:crypto_init]
  cbz w8, fail
  adrp x8, prng_ready
  ldr w8, [x8, :lo12:prng_ready]
  cbz w8, fail
success:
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
fail:
  wfe
  b fail
.balign 8
deadline: .quad 115200000
'''
    (out/'registration-gate.S').write_text(asm)
    subprocess.run(['clang-22','--target=aarch64-none-elf','-c',out/'registration-gate.S','-o',out/'gate.o'],check=True)
    subprocess.run(['ld.lld-22',f'-Ttext={cave:#x}','--entry=_start',f"--defsym=checkpoint={names['_vfs_mountroot']:#x}",f"--defsym=status={names['_native_apfs_load_status']:#x}",f"--defsym=crypto_init={names['_crypto_init']:#x}",f"--defsym=prng_ready={names['_prng_ready']:#x}",out/'gate.o','-o',out/'gate.elf'],check=True)
    subprocess.run(['llvm-objcopy-22','-O','binary',out/'gate.elf',out/'gate.bin'],check=True)
    gate=(out/'gate.bin').read_bytes()
    if len(gate)>192:raise ValueError('Gate overlaps panic renderer')
    data[offset:offset+192]=gate+bytes(192-len(gate))
    gate_names={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm-22',out/'gate.elf'],text=True).splitlines() if len(p:=line.split())==3}
    gated=out/'kernel.native-gated.macho';gated.write_bytes(data)
    sealer=ROOT/'sources/UniXNU/scripts/seal-source-crypto-kernel.py'
    subprocess.run([sys.executable,sealer,gated],check=True)
    cache=ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/kernelcache.decompressed'
    if sha(cache.read_bytes())!='f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7':raise ValueError('Apple kernelcache pin mismatch')
    kernel=out/'kernel.macho'
    subprocess.run([sys.executable,ROOT/'sources/UniXNU/kits/NativePrelink/emit_prelink.py',
                    '--kernel',gated,'--prelinked',cache,'--root','com.apple.filesystems.apfs',
                    '--slide=-0x1000000','--output',kernel],check=True)
    subprocess.run([sys.executable,sealer,kernel],check=True)
    final=kernel.read_bytes();image=macho(final)
    report=json.loads(kernel.with_suffix('.json').read_text())
    for module,digest in report['original_executable_sha256'].items():
        extent=next(e for e in report['extents'] if e['module']==module and e['segment']=='__TEXT_EXEC')
        at=backed_offset(image['segments'],extent['va'],extent['size'],len(final))
        if sha(final[at:at+extent['size']])!=digest:raise ValueError('Original component executable changed')
    report['candidate_sha256']=sha(final)
    kernel.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
    adt=(ROOT/'artifacts/xnu-owned-dram/kernel.macho.adt').read_bytes()
    from prepare_ramdisk_root_adt import decode
    from make_x910_bootstrap_adt import node
    tree=decode(adt)
    chosen=next(c for c in tree[1] if dict(c[0]).get('name')==b'chosen\0')
    existing=[v for k,v in chosen[0] if k=='crypto-hash-method']
    if existing and existing!=[b'sha2-384\0']:raise ValueError('Wrong crypto hash method')
    if not existing:chosen[0].append(('crypto-hash-method',b'sha2-384\0'))
    def encode(item):
        props,children=item
        return node(dict(props)['name'][:-1].decode(),[(k,v) for k,v in props if k!='name'],[encode(c) for c in children])
    from prepare_ramdisk_root_adt import add_ramdisk
    adt=add_ramdisk(encode(tree))
    (out/'kernel.macho.adt').write_bytes(adt)
    geometry=inspect(final)
    (out/'validation.json').write_text(json.dumps(geometry,indent=2)+'\n')
    manifest.update(kernel_sha256=sha(final),adt_sha256=sha(adt),requires_loader_owned_dram=True,
                    prelink=True,crypto_provider='original Apple corecrypto',source_provider_initializer_selected=False,original_crypto_post_unchanged=True,prelink_report='kernel.json',apfs_success_gate=True,
                    reset_requires=dict(vfs_mountroot_result=0,native_apfs_load_status=0,crypto_init=1,prng_ready=1),gate_success_va=gate_names['success'],blue_probe=False,
                    original_apple_executable_unchanged=True,apple_kernelcache_sha256=sha(cache.read_bytes()),
                    loader_span_bytes=geometry['span_bytes'],apfs_registered_observed=False,
                    filesystem_mounted=False,kind='Pinned Apple APFS restore volume mount diagnostic; no main iPadOS userland')
    import shutil
    disk=ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/restore-apfs.img'
    if sha(disk.read_bytes())!='aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05':raise ValueError('Restore volume hash mismatch')
    shutil.copyfile(disk,out/'restore-apfs.img')
    manifest.update(ramdisk_sha256=sha(disk.read_bytes()),ramdisk_bytes=disk.stat().st_size,restore_volume=True,main_ipados_system=False)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:manifest[k] for k in ('kernel_sha256','adt_sha256','loader_span_bytes','reset_requires')},indent=2))


if __name__=='__main__':main()
