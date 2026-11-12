#!/usr/bin/env python3
"""Read-only disassembly evidence for the X910 vendor UFS failure."""
from pathlib import Path
import capstone
import pefile

ROOT = Path(__file__).resolve().parents[1]
p = ROOT.parent/'Windows ARM/sources/Mu-Silicium/Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
pe = pefile.PE(str(p))
memory = pe.get_memory_mapped_image()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
md.detail = True
md.skipdata = True
ins = []
for section in pe.sections:
    if section.Characteristics & 0x20000000:
        ins += list(md.disasm(section.get_data(), section.VirtualAddress))

def show(index, before=10, after=15):
    for i in ins[max(0,index-before):index+after]: print(f'{i.address:08x} {i.mnemonic:8} {i.op_str}')

for label in [b'ufs_error_log: %x',b'UFS Unsupported Clock mode',b'ufs_clock_ungate with return value',b'UFS INQUIRY ID:']:
    at = memory.find(label)
    print('\nSTRING',label,hex(at))
    if at < 0: continue
    for index,i in enumerate(ins):
        if i.mnemonic != 'adrp' or len(i.operands)<2 or i.operands[1].imm != at & ~4095: continue
        reg = i.operands[0].reg
        for nxt in ins[index+1:index+9]:
            if nxt.mnemonic=='add' and len(nxt.operands)==3 and nxt.operands[1].reg==reg and nxt.operands[2].type==capstone.CS_OP_IMM and nxt.operands[2].imm==at & 4095:
                show(index,8,18)

for index,i in enumerate(ins):
    if i.mnemonic in ['mov','movz'] and '#0x98' in i.op_str:
        print('\nIMMEDIATE 98'); show(index)
