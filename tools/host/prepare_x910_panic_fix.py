"""Remove the inherited BCM2837 panic-buffer access from reviewed X910 copies.

This narrowly emulates the DT panic-region path returning when no pram exists.
Future source builds must enable XNU_DT_PANIC_REGION instead of this binary fix.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
from inspect_xnu_candidate import inspect

ROOT=Path(__file__).resolve().parents[1]
sha=lambda b:hashlib.sha256(b).hexdigest()
START=0xfffffff00794c794
END=0xfffffff00794c84c

def repair(data,reference):
    geometry=inspect(data)
    def offset(va):
        s=next(s for s in geometry['segments'] if s['base']<=va<s['base']+s['file_bytes'])
        return s['file_offset']+va-s['base']
    begin=offset(START);end=offset(END)
    if data[begin:end]!=reference[begin:end]:
        raise ValueError('Console function differs from pinned source build')
    words=struct.unpack_from('<3I',data,begin+0x10)
    if words!=(0x52880013,0x52980000,0x72a781e0):
        raise ValueError('Expected BCM2837 panic size/address setup')
    # Preserve w20=1 used by the video tail to choose graphics versus text.
    # The prologue and all video initialization remain intact.
    result=bytearray(data)
    struct.pack_into('<II',result,begin+0x10,0x52800034,0x14000020)
    if struct.unpack_from('<I',result,begin+0x14)[0]!=0x14000000|((0x94-0x14)//4):
        raise ValueError('Unexpected branch to video initialization')
    return bytes(result)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    manifest=json.loads((args.input/'manifest.json').read_text())
    original=ROOT/'artifacts/xnu-macos/download/q2q-xnu-source-5/kernel.source.arm64.macho'
    reference=original.read_bytes()
    if sha(reference)!='9e6d4aa4175f797be525264264add404eafe31dd5cdf0bea0234369d7a9efb6d':
        raise ValueError('Pinned source kernel changed')
    data=(args.input/'kernel.macho').read_bytes()
    adt=(args.input/'kernel.macho.adt').read_bytes()
    if sha(data)!=manifest['kernel_sha256'] or sha(adt)!=manifest['adt_sha256']:
        raise ValueError('Input kernel/ADT manifest mismatch')
    if sha(adt)!='202fe4346acdf88307a26622bd69eb1f5744ad653513a23d83bdfbd1162ea792':
        raise ValueError('Only the reviewed X910 ADT without pram is supported')
    args.output.mkdir(parents=True,exist_ok=True)
    kernel=args.output/'kernel.macho'
    kernel.write_bytes(repair(data,reference))
    (args.output/'kernel.macho.adt').write_bytes(adt)
    subprocess.run([sys.executable,ROOT/'sources/UniXNU/scripts/seal-source-crypto-kernel.py',kernel],check=True)
    inspect(kernel.read_bytes())
    audit=dict(original_kernel_sha256=sha(data),kernel_sha256=sha(kernel.read_bytes()),
               function='_PE_create_console',bad_board='BCM2837',bad_panic_pa='0x3c0fc000',
               patched_va=hex(START+0x10),video_tail_va=hex(START+0x94),
               original_instructions=['0x52880013','0x52980000'],
               semantic='No pram in the reviewed ADT: skip unsupported panic buffer, retain video setup',
               permanent_source_option='CONFIG_XNU_DT_PANIC_REGION=y',hardware_verified=False)
    (args.output/'panic-region-fix.json').write_text(json.dumps(audit,indent=2)+'\n')
    manifest.update(kernel_sha256=audit['kernel_sha256'],kind=manifest['kind']+'; X910 panic-region correction',
                    x910_panic_region_fixed=True,unsupported_panic_pa_access_bypassed=True)
    (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(audit,indent=2))

if __name__=='__main__':main()
