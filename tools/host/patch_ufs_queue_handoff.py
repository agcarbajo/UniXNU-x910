#!/usr/bin/env python3
"""Adopt idle inherited UFS queues before updating their descriptor bases."""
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
PREIMAGE='2fbb12edbade2d18f3f1807bc4e4a87439e0bb8258999df546708930625402ce'
START=0x27000
HOOKS={0xbbe0:(0x12054,0x500),0xd468:(0x10838,0x600),0x11d74:(0x10838,0x600),
       0x123d0:(0x10390,0x800),0x123fc:(0x10390,0xa00),0x12444:(0x10390,0xc00)}


def corrected(data,payload):
    if hashlib.sha256(data).hexdigest()!=PREIMAGE:raise ValueError('unknown v11 UFS preimage')
    pe=pefile.PE(data=data);extra=pe.sections[-1]
    if len(data)!=START or extra.Name!=b'.extra\0\0' or extra.SizeOfRawData!=0x2000 or len(payload)>0x1000:
        raise ValueError('unexpected extra-section layout/payload')
    result=bytearray(data)
    # Replace only the DMA-base-install block, preserving its HCS wait setup.
    code=bytes.fromhex('e00313aa')+bl(0x12328,START)
    code+=struct.pack('<I',0x34000000|(((0x1233c-0x1232c)//4)<<5))
    code+=bytes.fromhex('f903002a') # mov w25,w0
    code+=struct.pack('<I',0x14000000|((0x12398-0x12334)//4))
    code+=bytes.fromhex('1f2003d5')
    code+=pe.get_data(0x1232c,12) # original w20 countdown and w21 HCS offset
    code+=struct.pack('<I',0x14000000|((0x1236c-0x12348)//4))
    code+=bytes.fromhex('1f2003d5')*((0x48-len(code))//4)
    if len(code)!=0x48:raise ValueError('unexpected DMA replacement length')
    result[0x12324:0x1236c]=code
    for site,(target,offset) in HOOKS.items():
        if pe.get_data(site,4)!=bl(site,target):raise ValueError(f'call mismatch {site:x}')
        at=pe.get_offset_from_rva(site);result[at:at+4]=bl(site,START+offset)
    struct.pack_into('<I',result,extra.get_field_absolute_offset('Misc_VirtualSize'),0x3000)
    struct.pack_into('<I',result,extra.get_field_absolute_offset('SizeOfRawData'),0x3000)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),START+0x1000)
    struct.pack_into('<I',result,pe.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),pe.OPTIONAL_HEADER.SizeOfCode+0x1000)
    result+=payload+bytes(0x1000-len(payload))
    updated=pefile.PE(data=bytes(result))
    struct.pack_into('<I',result,updated.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),updated.generate_checksum())
    return bytes(result)


def main():
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(binary.read_bytes()).hexdigest() in {'9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05','6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6','1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'}:
        print('Pinned v13 includes queue handoff; preserving v12 reference export')
        return
    symbols={'vendor_snprintf':0x143d4,'vendor_log':0x198e0,'vendor_stall':0x19200,
             'vendor_hba_init':0x12054,'vendor_power_setup':0x10838,'vendor_uic':0x10390}
    with tempfile.TemporaryDirectory(prefix='x910-queue-handoff-') as folder:
        tmp=Path(folder)
        subprocess.run(['aarch64-linux-gnu-as',str(ROOT/'firmware/UfsQueueHandoff.S'),'-o',str(tmp/'handoff.o')],check=True)
        subprocess.run(['aarch64-linux-gnu-ld','-Ttext=0x27000','-e','ufs_queue_handoff',
                        *[f'--defsym={k}={v}' for k,v in symbols.items()],str(tmp/'handoff.o'),'-o',str(tmp/'handoff.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'handoff.elf'),str(tmp/'handoff.bin')],check=True)
        payload=(tmp/'handoff.bin').read_bytes()
    stage=ROOT/'artifacts/build';original=(stage/'UFSDxe-v11.efi').read_bytes()
    result=corrected(original,payload)
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if binary.read_bytes() not in (original,result):raise RuntimeError('unexpected build-tree UFS state')
    binary.write_bytes(result)
    (stage/'UFSDxe-v12.efi').write_bytes(result)
    (stage/'UfsQueueHandoff.bin').write_bytes(payload)
    info={'input_sha256':PREIMAGE,'output_sha256':hashlib.sha256(result).hexdigest(),
          'scope':'idle check -> stop/readback -> idle recheck -> aligned DMA base install/readback',
          'stop_poll_limit':10000,'queue_clear':False,'hce_reset':False,
          'restart':'original vendor UTRLRSR=1 at 0x12484',
          'failure_reasons':{'1':'pending queues','2':'invalid descriptor alignment/address','3':'stop timeout','4':'base readback mismatch'}}
    (stage/'UfsQueueHandoff.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info,indent=2))


if __name__=='__main__':main()
