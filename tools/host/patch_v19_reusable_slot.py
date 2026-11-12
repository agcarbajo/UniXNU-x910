#!/usr/bin/env python3
"""Require one UFS match without reserving a retired SMMU slot forever."""
import hashlib
import json
from patch_v17_storage_clock import assemble,checksum,ROOT,REPO

PREIMAGE='fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61'

def corrected(data,payload):
    if hashlib.sha256(data).hexdigest()!=PREIMAGE or len(payload)>0x1000:raise ValueError('unknown v17 UFS preimage or oversized payload')
    result=bytearray(data);result[0x2c000:0x2d000]=payload+bytes(0x1000-len(payload));return checksum(result)

def main():
    stage=ROOT/'artifacts/build';before=(stage/'UFSDxe-v17.efi').read_bytes()
    payload=assemble((ROOT/'firmware/UfsSmmuReusableSlot.S').read_text(),'0x2c000',
                     {'vendor_snprintf':0x143d4,'vendor_log':0x198e0,'vendor_send_error':0x119f8,'vendor_send_continue':0x11a14},'ufs_dma_gate')
    result=corrected(before,payload)
    target=REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if target.read_bytes() not in (before,result):raise RuntimeError('unexpected UFS state')
    target.write_bytes(result);(stage/'UFSDxe-v19.efi').write_bytes(result);(stage/'UfsSmmuReusableSlot.bin').write_bytes(payload)
    info={'output_sha256':hashlib.sha256(result).hexdigest(),'change':'do not pin S2CR0 when SMR0 is invalid or belongs to another SID; retire only exact original duplicate with S2CR0=0; full overlap scan before/after, no foreign slot writes',
          'hardware_validation':'pending; v18 reached boot manager but stage8 repeatedly rejected S2CR0=9'}
    (stage/'UfsSmmuReusableSlot.json').write_text(json.dumps(info,indent=2)+'\n');print(json.dumps(info,indent=2))

if __name__=='__main__':main()
