#!/usr/bin/env python3
"""Trace UFS open/NOP/query/submit/wait/cache calls, keeping original ABI."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import capstone
import pefile
from patch_ufs_peer_guard import bl

ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE='b3cc782b255bfd8e0f0d17ef6da2737010283c6cf73bbfd6cd8b4da33f642c5e'
START=0x28000
SITES=[0xa724,0xa754,0xa7d8,0xa818,0xa8a0,0xa8ac,0xa8b8,0xa780,
       0xe2e0,0xd028,0x10274,0x102b8,0x102c8,0x102e8,0x1035c,
       0x118ec,0x119a8,0x119bc,0x11a10,0x11a24,
       0xfb2c,0xfba4,0xfbb4,0xfbe4,0xbaf8]
SECTION_BYTES=((len(SITES)*0x200+0xfff)//0x1000)*0x1000


def describe(data):
    if hashlib.sha256(data).hexdigest()!=PREIMAGE:raise ValueError('unknown v12 UFS preimage')
    pe=pefile.PE(data=data);md=capstone.Cs(capstone.CS_ARCH_ARM64,capstone.CS_MODE_ARM)
    hooks=[]
    for index,site in enumerate(SITES):
        i=next(md.disasm(pe.get_data(site,4),site))
        if i.mnemonic!='bl':raise ValueError(f'not a direct call at {site:x}')
        hooks.append({'site':site,'target':int(i.op_str[1:],0),'stub':START+index*0x200})
    return hooks


def assembly(hooks):
    parts=['.text']
    for index,h in enumerate(hooks):
        site=h['site']
        parts += [f'.org {index*0x200}',f'.global io_{site:x}',f'io_{site:x}:','sub sp, sp, #0x140']
        for n in range(9):parts += [f'stp x{2*n}, x{2*n+1}, [sp, #{16*n}]']
        parts += ['stp x18, x30, [sp, #0x90]','mrs x9, nzcv','str x9, [sp, #0xa0]',
                  'mov x4, x1','mov x3, x0',f'adr x2, label_{site:x}',
                  'add x0, sp, #0xb0','mov x1, #0x80','bl vendor_snprintf',
                  'add x0, sp, #0xb0','mov w1, wzr','bl vendor_log',
                  'ldr x9, [sp, #0xa0]','msr nzcv, x9']
        for n in range(9):parts += [f'ldp x{2*n}, x{2*n+1}, [sp, #{16*n}]']
        parts += ['ldp x18, x30, [sp, #0x90]','add sp, sp, #0x140',f'b original_{site:x}',
                  f'label_{site:x}:',f'.asciz "X910 IO > {site:04x} {h["target"]:04x} x0=%x x1=%x"']
    return '\n'.join(parts)+'\n'


def corrected(data,payload,hooks):
    if describe(data)!=hooks:raise ValueError('hook metadata mismatch')
    pe=pefile.PE(data=data);extra=pe.sections[-1]
    if len(data)!=START or extra.Name!=b'.extra\0\0' or extra.SizeOfRawData!=0x3000 or len(payload)>SECTION_BYTES:
        raise ValueError('unexpected trace space/layout')
    result=bytearray(data)
    for h in hooks:
        at=pe.get_offset_from_rva(h['site']);result[at:at+4]=bl(h['site'],h['stub'])
    for field in ['Misc_VirtualSize','SizeOfRawData']:
        struct.pack_into('<I',result,extra.get_field_absolute_offset(field),0x3000+SECTION_BYTES)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),START+SECTION_BYTES)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),pe.OPTIONAL_HEADER.SizeOfCode+SECTION_BYTES)
    result+=payload+bytes(SECTION_BYTES-len(payload))
    updated=pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)


def main():
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(binary.read_bytes()).hexdigest() in ('6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6','1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v14/v15 includes IO trace; preserving v13 reference export')
        return
    stage=ROOT/'artifacts/build';data=(stage/'UFSDxe-v12.efi').read_bytes()
    hooks=describe(data);source=assembly(hooks)
    with tempfile.TemporaryDirectory(prefix='x910-ufs-io-') as folder:
        tmp=Path(folder);(tmp/'trace.S').write_text(source)
        subprocess.run(['aarch64-linux-gnu-as',str(tmp/'trace.S'),'-o',str(tmp/'trace.o')],check=True)
        symbols=['--defsym=vendor_snprintf=0x143d4','--defsym=vendor_log=0x198e0']
        symbols += [f'--defsym=original_{h["site"]:x}={h["target"]}' for h in hooks]
        subprocess.run(['aarch64-linux-gnu-ld','-Ttext=0x28000','-e','io_a724',*symbols,str(tmp/'trace.o'),'-o',str(tmp/'trace.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'trace.elf'),str(tmp/'trace.bin')],check=True)
        payload=(tmp/'trace.bin').read_bytes()
    result=corrected(data,payload,hooks)
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if binary.read_bytes() not in (data,result):raise RuntimeError('unexpected build-tree UFS state')
    binary.write_bytes(result)
    (stage/'UFSDxe-v13.efi').write_bytes(result)
    (stage/'UfsIoTrace.S').write_text(source)
    (stage/'UfsIoTrace.bin').write_bytes(payload)
    (stage/'UfsIoTrace.json').write_text(json.dumps(hooks,indent=2)+'\n')
    print('UFSDxe v13 SHA256 '+hashlib.sha256(result).hexdigest())


if __name__=='__main__':main()
