#!/usr/bin/env python3
"""Capture bounded/read-only SMMU state and decline first UFS DMA for review."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import pefile
from patch_ufs_peer_guard import bl

ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE='9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05'
START=0x2c000
CALLSITE=0x11a10


def corrected(data,payload):
    if hashlib.sha256(data).hexdigest()!=PREIMAGE:raise ValueError('unknown v13 UFS preimage')
    pe=pefile.PE(data=data);extra=pe.sections[-1]
    if len(data)!=START or extra.Name!=b'.extra\0\0' or extra.SizeOfRawData!=0x7000 or len(payload)>0x1000:
        raise ValueError('unexpected trace section layout')
    if pe.get_data(CALLSITE,4)!=bl(CALLSITE,0x2a400):raise ValueError('first DMA boundary changed')
    result=bytearray(data)
    struct.pack_into('<I',result,pe.get_offset_from_rva(CALLSITE),0x14000000|((START-CALLSITE)//4))
    for field in ['Misc_VirtualSize','SizeOfRawData']:
        struct.pack_into('<I',result,extra.get_field_absolute_offset(field),0x8000)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),START+0x1000)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),pe.OPTIONAL_HEADER.SizeOfCode+0x1000)
    result+=payload+bytes(0x1000-len(payload))
    updated=pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)


def main():
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(binary.read_bytes()).hexdigest() in ('1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v15 replaces v14 diagnostic gate; preserving snapshot reference')
        return
    symbols={'vendor_snprintf':0x143d4,'vendor_log':0x198e0,'vendor_send_error':0x119f8}
    with tempfile.TemporaryDirectory(prefix='x910-smmu-snapshot-') as folder:
        tmp=Path(folder)
        subprocess.run(['aarch64-linux-gnu-as',str(ROOT/'firmware/UfsSmmuSnapshot.S'),'-o',str(tmp/'probe.o')],check=True)
        subprocess.run(['aarch64-linux-gnu-ld','-Ttext=0x2c000','-e','ufs_dma_gate',
                        *[f'--defsym={k}={v}' for k,v in symbols.items()],str(tmp/'probe.o'),'-o',str(tmp/'probe.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'probe.elf'),str(tmp/'probe.bin')],check=True)
        payload=(tmp/'probe.bin').read_bytes()
    stage=ROOT/'artifacts/build';data=(stage/'UFSDxe-v13.efi').read_bytes()
    result=corrected(data,payload)
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if binary.read_bytes() not in (data,result):raise RuntimeError('unexpected build-tree UFS state')
    binary.write_bytes(result)
    (stage/'UFSDxe-v14.efi').write_bytes(result)
    (stage/'UfsSmmuSnapshot.bin').write_bytes(payload)
    info={'input_sha256':PREIMAGE,'output_sha256':hashlib.sha256(result).hexdigest(),
          'ufs_sid':'0x60','smmu_base':'0x15000000','max_read_span':'0x100000',
          'smmu_writes':False,'dma_issued':False,'result':-5,
          'purpose':'diagnostic mapping capture, deliberately not a boot candidate for storage use'}
    (stage/'UfsSmmuSnapshot.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info,indent=2))


if __name__=='__main__':main()
