"""Prepare a pinned Apple APFS root candidate without a forced reset."""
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
    native=ROOT/'artifacts/xnu-source-fixed/kernel.macho'
    out=ROOT/'artifacts/xnu-apfs-amfi-candidate';out.mkdir(exist_ok=True)
    manifest=json.loads(native.with_name('manifest.json').read_text())
    data=bytearray(native.read_bytes())
    if sha(data)!=manifest['kernel_sha256'] or manifest.get('reset_probe_installed'):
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
    gated=out/'kernel.native-gated.macho';gated.write_bytes(data)
    sealer=ROOT/'sources/UniXNU/scripts/seal-source-crypto-kernel.py'
    subprocess.run([sys.executable,sealer,gated],check=True)
    cache=ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/kernelcache.decompressed'
    if sha(cache.read_bytes())!='f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7':raise ValueError('Apple kernelcache pin mismatch')
    kernel=out/'kernel.macho'
    subprocess.run([sys.executable,ROOT/'sources/UniXNU/kits/NativePrelink/emit_prelink.py',
                    '--kernel',gated,'--prelinked',cache,'--root','com.apple.filesystems.apfs',
                    '--root','com.apple.AppleFSCompression.AppleFSCompressionTypeZlib','--root','com.apple.kec.Compression','--root','com.apple.driver.AppleMobileFileIntegrity','--early-security-init','com.apple.driver.AppleMobileFileIntegrity=0xfffffff005ab4ae0','--slide=-0x1000000','--output',kernel],check=True)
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
                    prelink=True,crypto_provider='original Apple corecrypto',source_provider_initializer_selected=False,original_crypto_post_unchanged=True,prelink_report='kernel.json',apfs_success_gate=False,
                    reset_requires=None,gate_success_va=None,blue_probe=True,
                    original_apple_executable_unchanged=True,apple_kernelcache_sha256=sha(cache.read_bytes()),
                    loader_span_bytes=geometry['span_bytes'],apfs_registered_observed=False,
                    filesystem_mounted=False,kind='Pinned Apple APFS root candidate without forced reset; mount unproven')
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:manifest[k] for k in ('kernel_sha256','adt_sha256','loader_span_bytes','reset_requires')},indent=2))


if __name__=='__main__':main()
