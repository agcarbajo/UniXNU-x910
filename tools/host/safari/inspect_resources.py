"""Disassemble selected original Safari methods and annotate selectors/CFStrings. Read-only."""
import argparse
from pathlib import Path
import re
import struct

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from capstone.arm64_const import ARM64_OP_IMM, ARM64_OP_MEM, ARM64_OP_REG
from cache_reader import Cache


class Analysis:
    def __init__(self, cache):
        self.cache = cache
        self.disassembler = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        self.disassembler.detail = True

    def selector(self, address):
        try:
            code = list(self.disassembler.disasm(self.cache.read(address, 12), address))
            if len(code) < 2 or code[0].mnemonic != 'adrp' or code[0].reg_name(code[0].operands[0].reg) != 'x1' or code[1].mnemonic != 'ldr':
                return ''
            pointer = code[0].operands[1].imm+code[1].operands[1].mem.disp
            return self.cache.string(self.cache.u64(pointer)&0x7ffffffff)
        except (ValueError, IndexError):
            return ''

    def description(self, address):
        try:
            data = self.cache.read(address, 32)
            _, flags, pointer, length = struct.unpack('<4Q', data)
            if flags in (0x7c8, 0x7d0, 0x7c0) and 0 < length < 500:
                pointer &= 0x7ffffffff
                raw = self.cache.read(pointer, length*(2 if flags == 0x7d0 else 1))
                return 'CFString '+repr(raw.decode('utf-16le' if flags == 0x7d0 else 'utf8', errors='replace'))
            value = self.cache.string(address)
            if value and all(c.isprintable() for c in value) and len(value) < 180:
                return repr(value)
        except (ValueError, UnicodeError):
            pass
        return ''

    def disassemble(self, address, size):
        registers = {}
        lines = []
        for insn in self.disassembler.disasm(self.cache.read(address, size), address):
            annotation = ''
            ops = insn.operands
            if insn.mnemonic in ('adr', 'adrp'):
                registers[ops[0].reg] = ops[1].imm
            elif insn.mnemonic == 'add' and len(ops) == 3 and ops[2].type == ARM64_OP_IMM and ops[1].reg in registers:
                value = registers[ops[1].reg]+ops[2].imm
                registers[ops[0].reg] = value
                annotation = self.description(value)
            elif insn.mnemonic == 'ldr' and len(ops) == 2 and ops[1].type == ARM64_OP_MEM and ops[1].mem.base in registers:
                location = registers[ops[1].mem.base]+ops[1].mem.disp
                try:
                    value = self.cache.u64(location)&0x7ffffffff
                    registers[ops[0].reg] = value
                    annotation = self.description(value)
                except ValueError:
                    pass
            elif insn.mnemonic in ('bl', 'b') and ops[0].type == ARM64_OP_IMM:
                annotation = self.selector(ops[0].imm)
            lines.append(f'{insn.address:#x}: {insn.mnemonic:8} {insn.op_str}'+(' ; '+annotation if annotation else ''))
            if insn.mnemonic == 'bl':
                registers = {reg:value for reg,value in registers.items() if int(self.disassembler.reg_name(reg)[1:]) >= 19}
        return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--address', type=lambda s:int(s,0), required=True)
    parser.add_argument('--size', type=lambda s:int(s,0), default=512)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = Analysis(Cache(args.cache)).disassemble(args.address, args.size)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result+'\n')
    print(result)
