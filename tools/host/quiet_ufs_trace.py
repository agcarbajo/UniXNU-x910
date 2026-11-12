#!/usr/bin/env python3
"""Restore native hot-path calls; keep guarded unique SID handoff and all errors."""
import hashlib
import json
import struct
import subprocess
import tempfile
import pefile
from patch_ufs_smmu_snapshot import ROOT,REPO
from patch_ufs_peer_guard import bl

PREIMAGE='1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f'

def corrected(data,payload,hooks):
    if hashlib.sha256(data).hexdigest()!=PREIMAGE:raise ValueError('unknown v15 preimage')
    if len(payload)>0x1000:raise ValueError('gate too large')
    pe=pefile.PE(data=data);result=bytearray(data)
    for hook in hooks:
        site=hook['site']
        if site==0x11a10:continue # keep the full SMMU guard at the first doorbell
        if pe.get_data(site,4)!=bl(site,hook['stub']):raise ValueError('trace call changed')
        offset=pe.get_offset_from_rva(site)
        result[offset:offset+4]=bl(site,hook['target'])
    result[0x2c000:0x2d000]=payload+bytes(0x1000-len(payload))
    updated=pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)

def main():
    current=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(current.read_bytes()).hexdigest() in ('fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v17 retains quiet native calls; preserving v16 reference')
        return
    stage=ROOT/'artifacts/build'
    symbols={'vendor_snprintf':0x143d4,'vendor_log':0x198e0,'vendor_send_error':0x119f8,'vendor_send_continue':0x11a14}
    with tempfile.TemporaryDirectory(prefix='x910-quiet-ufs-') as folder:
        tmp=__import__('pathlib').Path(folder)
        subprocess.run(['aarch64-linux-gnu-as','--defsym','QUIET_LOGS=1',str(ROOT/'firmware/UfsSmmuUniqueStream.S'),'-o',str(tmp/'p.o')],check=True)
        subprocess.run(['aarch64-linux-gnu-ld','-Ttext=0x2c000','-e','ufs_dma_gate',*[f'--defsym={k}={v}' for k,v in symbols.items()],str(tmp/'p.o'),'-o',str(tmp/'p.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'p.elf'),str(tmp/'p.bin')],check=True)
        payload=(tmp/'p.bin').read_bytes()
    hooks=json.loads((stage/'UfsIoTrace.json').read_text())
    result=corrected((stage/'UFSDxe-v15.efi').read_bytes(),payload,hooks)
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if binary.read_bytes() not in ((stage/'UFSDxe-v15.efi').read_bytes(),result):raise RuntimeError('unknown build-tree UFS state')
    binary.write_bytes(result)
    (stage/'UFSDxe-v16.efi').write_bytes(result)
    (stage/'UfsSmmuUniqueQuiet.bin').write_bytes(payload)
    info={'output_sha256':hashlib.sha256(result).hexdigest(),'restored_native_calls':24,'ufs_guard':'every submit; success logs on duplicate retirement only; failures always logged',
          'hardware_validation':'pending; v15 video crosses DMA repeatedly without visible reset, further dispatch is obscured by logs'}
    (stage/'UfsSmmuUniqueQuiet.json').write_text(json.dumps(info,indent=2)+'\n');print(json.dumps(info,indent=2))

if __name__=='__main__':main()
