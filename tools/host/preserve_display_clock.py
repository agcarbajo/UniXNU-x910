#!/usr/bin/env python3
"""Keep Samsung's inherited display state during initial Clock DCD takeover.

Remove only the final display RSCC AHB entry from the enable-dependency list.
No EnableClock method, UFS request, voltage corner or return value is patched.
The removed pointer's DIR64 relocation must also become ABSOLUTE: otherwise
relocating a zero pointer would turn it into a non-null image-base pointer.
"""
import hashlib
import json
from pathlib import Path
import struct
import pefile

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE = '1adfceba780276df023175286651a3399717586ddc58d627dcaa2b9c88a0280b'
SLOT = 0x2e468
LIST = 0x2e448
EXPECTED = [0x14717,0x13eb4,0x14749,0x14086,0x13200,0]


def patched(data):
    if hashlib.sha256(data).hexdigest() != PREIMAGE:
        raise ValueError('unknown traced ClockDxe preimage')
    pe = pefile.PE(data=data)
    if list(struct.unpack('<6Q',pe.get_data(LIST,48))) != EXPECTED:
        raise ValueError('unexpected DCD enable-dependency table')
    name = b'disp_cc_mdss_rscc_ahb_clk\0'
    if pe.get_data(EXPECTED[4],len(name)) != name:
        raise ValueError('unexpected display dependency name')
    entries = [e for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries if e.rva == SLOT]
    if len(entries) != 1 or entries[0].type != 10:
        raise ValueError('expected exactly one DIR64 relocation for removed pointer')
    entry = entries[0]
    result = bytearray(data)
    struct.pack_into('<Q',result,pe.get_offset_from_rva(SLOT),0)
    offset = entry.struct.get_file_offset()
    word = struct.unpack_from('<H',result,offset)[0]
    struct.pack_into('<H',result,offset,word & 0xfff)
    updated = pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)


def main():
    current=REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    if hashlib.sha256(current.read_bytes()).hexdigest()=='21e47f32b4c9bcc8db4cdbcac9fa3e0cfe29a40a94dec9fa855e3670c4a20cbd':
        print('Pinned v17 includes native Clock reference, display preservation and RSC trace')
        return

    stage = ROOT/'artifacts/build'
    original = (stage/'ClockDxe-v9.efi').read_bytes()
    result = patched(original)
    target = REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    if target.read_bytes() not in (original,result):
        raise RuntimeError('unexpected build-tree Clock state')
    target.write_bytes(result)
    (stage/'ClockDxe-v10.efi').write_bytes(result)
    info = {'input_sha256':PREIMAGE,'output_sha256':hashlib.sha256(result).hexdigest(),
            'removed_enable_dependency':'disp_cc_mdss_rscc_ahb_clk',
            'pointer_rva':hex(SLOT),'relocation':'DIR64 -> ABSOLUTE',
            'purpose':'preserve inherited display state; physical validation pending',
            'remaining_enable_dependencies':['gcc_camera_xo_clk','gcc_camera_ahb_clk','gcc_video_xo_clk','gcc_video_ahb_clk']}
    (stage/'ClockDisplayTakeover.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info,indent=2))


if __name__ == '__main__': main()
