#!/usr/bin/env python3
"""Trace selected ClockDxe init calls without changing their arguments/results.

Each call goes to a register/flags preserving log stub, then tail-branches to
its original direct or indirect target. The original target returns straight
to the original continuation. No guessed clock/voltage changes or error skips.
"""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import capstone
import pefile

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE = '46a5fe726e6c31177a99a17c40ccbcfbf15db038a633e262a331251c6a41dd01'
START = 0x32000
SECTION_BYTES = 0x4000
# The first hook is after the constructor that initializes gBS; the logger
# can safely locate its Env output protocol from this point onward.
SITES = [0x1280,0x12b4,0x12f0,0x132c,0x1368,0x13a4,0x13e0,0x1414,0x1448,
         0x120c,0x1b14,0x1b18,0x1b1c,0x5c58,0x5c94,
         0x5888,0x58a8,0x598c,0x5a68,0x5a74,0x5aac,0x5af0,0x5b34,
         0x5b64,0x5b7c,0x5ba4,0x5bd0,0x5c0c,0x5c28,0x5c3c,
         0xc4ac,0xc4b0,0xc4e0,0xc4f0,0xc53c,0xc54c,
         0xc510,0xc524,0xc578,0x31d4,0x32a8,0x32cc,0x4f24,0x4f38,0x4bf4,
         0x2e94,0x2b98,0x2ba4,0x2bc8,0x2bd8,0x2bf4,0x2c44,0xe49c,
         0x2e58,0x2eb8,0x2f08,0x2ca8,0x2cb8,0x2d10,0x2d24]


def describe(data):
    if hashlib.sha256(data).hexdigest() != PREIMAGE:
        raise ValueError('unknown native ClockDxe preimage')
    pe = pefile.PE(data=data)
    md = capstone.Cs(capstone.CS_ARCH_ARM64,capstone.CS_MODE_ARM)
    hooks = []
    for index,site in enumerate(SITES):
        instruction = next(md.disasm(pe.get_data(site,4),site))
        if instruction.mnemonic not in ('bl','blr'):
            raise ValueError(f'not a call at {site:x}')
        hooks.append({'site':site,'stub':START+index*0x100,
                      'kind':instruction.mnemonic,'target':instruction.op_str,
                      'original':pe.get_data(site,4).hex()})
    return hooks


def assembly(hooks):
    parts = ['.text']
    for index,hook in enumerate(hooks):
        site = hook['site']
        parts += [f'.org {index*0x100}',f'.global trace_{site:x}',f'trace_{site:x}:',
                  'sub sp, sp, #0xb0']
        for pair in range(9): parts += [f'stp x{pair*2}, x{pair*2+1}, [sp, #{pair*16}]']
        parts += ['stp x18, x30, [sp, #0x90]','mrs x9, nzcv','str x9, [sp, #0xa0]',
                  'mov x3, x1','mov x2, x0',
                  'mov w0, #0x80000000',f'adr x1, label_{site:x}',
                  'bl vendor_debug', 'ldr x9, [sp, #0xa0]','msr nzcv, x9']
        for pair in range(9): parts += [f'ldp x{pair*2}, x{pair*2+1}, [sp, #{pair*16}]']
        parts += ['ldp x18, x30, [sp, #0x90]','add sp, sp, #0xb0']
        parts += [f'b original_{site:x}' if hook['kind']=='bl' else 'br '+hook['target']]
        detail = ' ctx=%lx name=%a' if site in (0xc510,0xc578) else ' x0=%lx x1=%lx'
        parts += [f'label_{site:x}:',f'.asciz "X910 CLK > {site:04x} {hook["target"]}{detail}\\n"']
    return '\n'.join(parts)+'\n'


def patched(data, payload, hooks):
    if describe(data) != hooks: raise ValueError('hook metadata mismatch')
    pe = pefile.PE(data=data)
    if len(data) != START or len(payload)>SECTION_BYTES:
        raise ValueError('unexpected Clock PE layout / oversized trace')
    header = pe.sections[-1].get_file_offset()+40
    if any(data[header:header+40]) or header+40>pe.OPTIONAL_HEADER.SizeOfHeaders:
        raise ValueError('no spare PE section header')
    result = bytearray(data)
    struct.pack_into('<H',result,pe.FILE_HEADER.get_field_absolute_offset('NumberOfSections'),4)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),START+SECTION_BYTES)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),pe.OPTIONAL_HEADER.SizeOfCode+SECTION_BYTES)
    result[header:header+40] = struct.pack('<8sIIIIIIHHI',b'.trace\0\0',len(payload),START,
                                         SECTION_BYTES,START,0,0,0,0,0x60000020)
    for hook in hooks:
        site = hook['site']
        offset = pe.get_offset_from_rva(site)
        result[offset:offset+4] = struct.pack('<I',0x94000000 | ((hook['stub']-site)//4))
    result += payload+bytes(SECTION_BYTES-len(payload))
    updated = pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)


def main():
    current=REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    if hashlib.sha256(current.read_bytes()).hexdigest()=='21e47f32b4c9bcc8db4cdbcac9fa3e0cfe29a40a94dec9fa855e3670c4a20cbd':
        print('Pinned v17 includes native Clock reference, display preservation and RSC trace')
        return

    binary = REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    original = ROOT/'sources/mu-gts9wifi-reference/gts9wifi/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    data = original.read_bytes()
    hooks = describe(data)
    stage = ROOT/'artifacts/build'
    source = assembly(hooks)
    with tempfile.TemporaryDirectory(prefix='x910-clock-trace-') as folder:
        tmp = Path(folder)
        (tmp/'trace.S').write_text(source)
        subprocess.run(['aarch64-linux-gnu-as',str(tmp/'trace.S'),'-o',str(tmp/'trace.o')],check=True)
        symbols = ['--defsym=vendor_debug=0x9484']
        symbols += [f'--defsym=original_{h["site"]:x}={h["target"][1:]}' for h in hooks if h['kind']=='bl']
        subprocess.run(['aarch64-linux-gnu-ld',f'-Ttext=0x{START:x}', '-e','trace_120c',*symbols,
                        str(tmp/'trace.o'),'-o',str(tmp/'trace.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'trace.elf'),str(tmp/'trace.bin')],check=True)
        payload = (tmp/'trace.bin').read_bytes()
    result = patched(data,payload,hooks)
    old_sha = hashlib.sha256(binary.read_bytes()).hexdigest()
    if binary.read_bytes() not in (data,result) and old_sha not in {
            '962fa6fe4699a2e613a00c0493099b6376299a468989eb0b3a150eea1b5bc636',
            'a75caf8d308e5e8ded70d480e992716a6e5c60f000daeb09eca58a6ac344cb50',
            '56fd878b62c3ee7fa72dab20cbafb80e6e343ed102aeb92741ddadad145a57f9'}:
        raise RuntimeError('unknown build-tree Clock state')
    binary.write_bytes(result)
    (stage/'ClockTrace.bin').write_bytes(payload)
    (stage/'ClockTrace.S').write_text(source)
    (stage/'ClockTrace.json').write_text(json.dumps(hooks,indent=2)+'\n')
    (stage/'ClockDxe-v9.efi').write_bytes(result)
    print('ClockDxe v9 SHA256 '+hashlib.sha256(result).hexdigest())


if __name__ == '__main__': main()
