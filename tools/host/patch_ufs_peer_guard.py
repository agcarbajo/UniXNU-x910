#!/usr/bin/env python3
"""Bound inherited UFS peer-UIC doorbell waits without clearing queues."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import pefile

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE = 'caae7cdec867274940f35722ab92048bd1aa84a24ed4078718f9dc7b31095f35'
START = 0x26000


def bl(site,target): return struct.pack('<I',0x94000000|(((target-site)//4)&0x3ffffff))


def corrected(data,payload):
    if hashlib.sha256(data).hexdigest()!=PREIMAGE:
        raise ValueError('unknown v5 UFS preimage')
    pe = pefile.PE(data=data)
    extra = pe.sections[-1]
    if len(data)!=START or extra.Name!=b'.extra\0\0' or len(payload)>0x1000:
        raise ValueError('unexpected extra-section layout or payload size')
    if pe.get_data(0x10408,16)!=bytes.fromhex('0b6969b86b0000342b00805204000014'):
        raise ValueError('unexpected peer queue-poll instructions')
    # There is exactly one capability call in the v5 post-link wrapper.
    sites = [s for s in range(0x25800,0x26000,4) if pe.get_data(s,4)==bl(s,0x11e4c)]
    if len(sites)!=1: raise ValueError('unexpected peer resume call count')
    result = bytearray(data)
    # x20 is the original vendor UIC context; use its existing timeout reporter.
    code = bytes.fromhex('e00314aa')+bl(0x1040c,START)
    code += struct.pack('<I',0x35000000|(((0x104f0-0x10410)//4)<<5))
    code += struct.pack('<I',0x14000000|((0x10430-0x10414)//4))
    result[pe.get_offset_from_rva(0x10408):pe.get_offset_from_rva(0x10408)+16]=code
    site=sites[0]
    result[pe.get_offset_from_rva(site):pe.get_offset_from_rva(site)+4]=bl(site,START+0x300)
    struct.pack_into('<I',result,extra.get_field_absolute_offset('Misc_VirtualSize'),0x2000)
    struct.pack_into('<I',result,extra.get_field_absolute_offset('SizeOfRawData'),0x2000)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),START+0x1000)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),pe.OPTIONAL_HEADER.SizeOfCode+0x1000)
    result += payload+bytes(0x1000-len(payload))
    updated=pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)


def main():
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(binary.read_bytes()).hexdigest() in ('6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6','1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v14/v15 includes peer guard; preserving v11 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() in {'b3cc782b255bfd8e0f0d17ef6da2737010283c6cf73bbfd6cd8b4da33f642c5e','9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05'}:
        print('Pinned v12 includes peer guard; preserving v11 reference export')
        return
    symbols={'vendor_snprintf':0x143d4,'vendor_log':0x198e0,'vendor_stall':0x19200,'vendor_peer_capability':0x11e4c}
    with tempfile.TemporaryDirectory(prefix='x910-peer-guard-') as folder:
        tmp=Path(folder)
        subprocess.run(['aarch64-linux-gnu-as',str(ROOT/'firmware/UfsPeerQueueGuard.S'),'-o',str(tmp/'guard.o')],check=True)
        subprocess.run(['aarch64-linux-gnu-ld','-Ttext=0x26000','-e','ufs_peer_queue_guard',
                        *[f'--defsym={k}={v}' for k,v in symbols.items()],str(tmp/'guard.o'),'-o',str(tmp/'guard.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'guard.elf'),str(tmp/'guard.bin')],check=True)
        payload=(tmp/'guard.bin').read_bytes()
    stage=ROOT/'artifacts/build'
    original=(stage/'UFSDxe-v5.efi').read_bytes()
    result=corrected(original,payload)
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if binary.read_bytes() not in (original,result): raise RuntimeError('unexpected build-tree UFS state')
    binary.write_bytes(result)
    (stage/'UfsPeerQueueGuard.bin').write_bytes(payload)
    (stage/'UFSDxe-v11.efi').write_bytes(result)
    info={'input_sha256':PREIMAGE,'output_sha256':hashlib.sha256(result).hexdigest(),
          'poll_limit':100000,'delay_us':1,'queue_writes':False,
          'timeout_result':-5,'timeout_route':'original vendor UIC error reporter'}
    (stage/'UfsPeerQueueGuard.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info,indent=2))


if __name__=='__main__':main()
