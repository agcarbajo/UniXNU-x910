#!/usr/bin/env python3
"""Replace the v14 diagnostic gate with a narrowly pinned UFS SMR handoff."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import pefile
from patch_ufs_smmu_snapshot import corrected as extend, ROOT, REPO

def corrected(data,payload):
    # Same layout extension as v14, but a different replacement gate.
    return extend(data,payload)

def main():
    current=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(current.read_bytes()).hexdigest() in ('1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v16 retains unique-stream guard; preserving v15 reference')
        return
    symbols={'vendor_snprintf':0x143d4,'vendor_log':0x198e0,
             'vendor_send_error':0x119f8,'vendor_send_continue':0x11a14}
    with tempfile.TemporaryDirectory(prefix='x910-unique-stream-') as folder:
        tmp=Path(folder)
        subprocess.run(['aarch64-linux-gnu-as',str(ROOT/'firmware/UfsSmmuUniqueStream.S'),'-o',str(tmp/'p.o')],check=True)
        subprocess.run(['aarch64-linux-gnu-ld','-Ttext=0x2c000','-e','ufs_dma_gate',
                        *[f'--defsym={k}={v}' for k,v in symbols.items()],str(tmp/'p.o'),'-o',str(tmp/'p.elf')],check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','--only-section=.text',str(tmp/'p.elf'),str(tmp/'p.bin')],check=True)
        payload=(tmp/'p.bin').read_bytes()
    stage=ROOT/'artifacts/build'
    result=corrected((stage/'UFSDxe-v13.efi').read_bytes(),payload)
    binary=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if binary.read_bytes() not in ((stage/'UFSDxe-v14.efi').read_bytes(),result):
        raise RuntimeError('unexpected build-tree UFS preimage')
    binary.write_bytes(result)
    (stage/'UFSDxe-v15.efi').write_bytes(result)
    (stage/'UfsSmmuUniqueStream.bin').write_bytes(payload)
    info={'output_sha256':hashlib.sha256(result).hexdigest(),'only_mmio_write':'0x15000800: 0x80000060 -> 0x60',
          'retained_entry':8,'ufs_sid':'0x60','dma':'allowed only after exact layout, idle queues, complete overlap scan and readback',
          'hardware_validation':'pending; hypothesis: duplicate stream match causes first-DMA reset'}
    (stage/'UfsSmmuUniqueStream.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info,indent=2))

if __name__=='__main__':main()
