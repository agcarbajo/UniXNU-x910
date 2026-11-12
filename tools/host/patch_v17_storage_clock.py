#!/usr/bin/env python3
"""Allow native concurrent UFS submissions after handoff; trace RSC Clock stages."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import pefile
import capstone
from patch_ufs_smmu_snapshot import ROOT,REPO
from patch_ufs_peer_guard import bl
from trace_native_clock import assembly

UFS_PRE='1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a'
CLOCK_PRE='56fd878b62c3ee7fa72dab20cbafb80e6e343ed102aeb92741ddadad145a57f9'
CLOCK_SITES=[0x4c3c,0x4c74,0x4c94,0x4cdc,0x4d2c]

def checksum(data):
    pe=pefile.PE(data=bytes(data));struct.pack_into('<I',data,pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),pe.generate_checksum())
    return bytes(data)

def patch_ufs(data,payload):
    if hashlib.sha256(data).hexdigest()!=UFS_PRE or len(payload)>0x1000:raise ValueError('invalid UFS preimage/payload')
    out=bytearray(data);out[0x2c000:0x2d000]=payload+bytes(0x1000-len(payload));return checksum(out)

def clock_hooks(data):
    if hashlib.sha256(data).hexdigest()!=CLOCK_PRE:raise ValueError('invalid Clock preimage')
    pe=pefile.PE(data=data);md=capstone.Cs(capstone.CS_ARCH_ARM64,capstone.CS_MODE_ARM);hooks=[]
    for index,site in enumerate(CLOCK_SITES):
        i=next(md.disasm(pe.get_data(site,4),site))
        if i.mnemonic!='bl':raise ValueError('unexpected call')
        hooks.append({'site':site,'stub':0x36000+index*0x100,'kind':'bl','target':i.op_str,'original':i.bytes.hex()})
    return hooks

def patch_clock(data,payload,hooks):
    if clock_hooks(data)!=hooks or len(payload)>0x1000 or len(data)!=0x36000:raise ValueError('invalid Clock layout')
    pe=pefile.PE(data=data);out=bytearray(data);section=pe.sections[-1]
    for field in ['Misc_VirtualSize','SizeOfRawData']:
        struct.pack_into('<I',out,section.get_field_absolute_offset(field),0x5000)
    struct.pack_into('<I',out,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),0x37000)
    struct.pack_into('<I',out,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),pe.OPTIONAL_HEADER.SizeOfCode+0x1000)
    for h in hooks:out[pe.get_offset_from_rva(h['site']):pe.get_offset_from_rva(h['site'])+4]=bl(h['site'],h['stub'])
    out+=payload+bytes(0x1000-len(payload));return checksum(out)

def assemble(source,start,symbols,entry,defs=()):
    with tempfile.TemporaryDirectory(prefix='x910-v17-') as folder:
        p=Path(folder);(p/'p.S').write_text(source)
        subprocess.run(['aarch64-linux-gnu-as',*defs,str(p/'p.S'),'-o',str(p/'p.o')],check=True)
        subprocess.run(['aarch64-linux-gnu-ld',f'-Ttext={start}','-e',entry,*[f'--defsym={k}={v}' for k,v in symbols.items()],str(p/'p.o'),'-o',str(p/'p.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(p/'p.elf'),str(p/'p.bin')],check=True)
        return (p/'p.bin').read_bytes()

def main():
    current=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(current.read_bytes()).hexdigest()=='2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c':
        clock=REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
        if hashlib.sha256(clock.read_bytes()).hexdigest()!='21e47f32b4c9bcc8db4cdbcac9fa3e0cfe29a40a94dec9fa855e3670c4a20cbd':
            raise RuntimeError('unexpected Clock state with UFS v19')
        print('Pinned v19 includes v17 base; preserving reference exports')
        return
    stage=ROOT/'artifacts/build'
    ufs_data=(stage/'UFSDxe-v16.efi').read_bytes();clock_data=(stage/'ClockDxe-v10.efi').read_bytes()
    ufs_payload=assemble((ROOT/'firmware/UfsSmmuConcurrentStream.S').read_text(),'0x2c000',
                        {'vendor_snprintf':0x143d4,'vendor_log':0x198e0,'vendor_send_error':0x119f8,'vendor_send_continue':0x11a14},'ufs_dma_gate',('--defsym','QUIET_LOGS=1'))
    hooks=clock_hooks(clock_data);source=assembly(hooks)
    clock_payload=assemble(source,'0x36000',{'vendor_debug':0x9484,**{f'original_{h["site"]:x}':h['target'][1:] for h in hooks}},'trace_4c3c')
    ufs=patch_ufs(ufs_data,ufs_payload);clock=patch_clock(clock_data,clock_payload,hooks)
    for name,old,result,payload in [('UFSDxe',ufs_data,ufs,ufs_payload),('ClockDxe',clock_data,clock,clock_payload)]:
        target=REPO/f'Binaries/dm2q/QcomPkg/Drivers/{name}/{name}.patched.efi'
        if target.read_bytes() not in (old,result):raise RuntimeError(f'unknown build-tree {name} state')
        target.write_bytes(result);(stage/f'{name}-v17.efi').write_bytes(result)
        (stage/f'{name}-v17.bin').write_bytes(payload)
    (stage/'ClockRscTrace.S').write_text(source);(stage/'ClockRscTrace.json').write_text(json.dumps(hooks,indent=2)+'\n')
    info={'UFSDxe_sha256':hashlib.sha256(ufs).hexdigest(),'ClockDxe_sha256':hashlib.sha256(clock).hexdigest(),
          'ufs_change':'queue-idle required only before SMR0 retirement; existing unique mapping permits native concurrent submissions; reject stage/value logged',
          'clock_change':'five preserving pre-call traces of RSC power domain path; no request, result, rail or lock modification'}
    (stage/'V17StorageClock.json').write_text(json.dumps(info,indent=2)+'\n');print(json.dumps(info,indent=2))

if __name__=='__main__':main()
