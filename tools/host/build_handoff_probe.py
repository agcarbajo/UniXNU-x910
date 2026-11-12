#!/usr/bin/env python3
"""Build a synthetic Mach-O loader fixture. It is not a compiled XNU kernel."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.check_output([str(a) for a in args], stderr=subprocess.STDOUT).decode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qemu', action='store_true')
    parser.add_argument('--owned-dram',action='store_true')
    parser.add_argument('--ramdisk',action='store_true')
    args = parser.parse_args()
    if args.ramdisk: args.owned_dram=True
    output = ROOT/'artifacts/handoff-probe'/('qemu' if args.qemu else 'x910')
    if args.owned_dram:output=ROOT/'artifacts/darwinboot-owned/qemu-fixture'
    if args.ramdisk:output=ROOT/'artifacts/ramdisk-root/qemu-fixture'
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT/'firmware/HandoffProbe'
    shared = ROOT/'sources/UniXNU/drivers/DarwinBoot/DarwinBootPkg/Driver'
    clang = shutil.which('clang-22')
    ld = shutil.which('ld.lld-22')
    objcopy = shutil.which('llvm-objcopy-22')
    nm = shutil.which('llvm-nm-22')
    if not all((clang, ld, objcopy, nm)):
        raise SystemExit('LLVM 22 is required')
    flags = ['--target=aarch64-none-elf', '-O2', '-ffreestanding', '-fno-builtin',
             '-fno-stack-protector', '-mgeneral-regs-only', '-fpie', '-Wall', '-Wextra', '-Werror',
             '-I'+str(source), '-I'+str(shared), '-DHANDOFF_QEMU='+str(int(args.qemu)),
             '-DHANDOFF_OWNED_DRAM='+str(int(args.owned_dram)),
             '-DHANDOFF_RAMDISK='+str(int(args.ramdisk))]
    log = ''
    for file in ('Entry.S', 'Probe.c'):
        log += run(clang, *flags, '-c', source/file, '-o', output/(file+'.o'))
    log += run(ld, '-T', source/'link.ld', output/'Entry.S.o', output/'Probe.c.o', '-o', output/'probe.elf')
    log += run(objcopy, '-O', 'binary', output/'probe.elf', output/'code.bin')
    symbols = {line.split()[2]: int(line.split()[0],16) for line in run(nm, '--defined-only', output/'probe.elf').splitlines() if len(line.split())==3}
    base = 0xfffffff007004000
    text_bytes = symbols['__bss_start']-base
    end = symbols['__image_end']
    code = (output/'code.bin').read_bytes()
    if symbols['_start'] != base+4096 or len(code)>text_bytes-4096 or text_bytes>0x100000:
        raise ValueError('Unexpected linked probe geometry')
    def segment(name, address, size, offset, length, protection):
        return struct.pack('<II16sQQQQiiII', 0x19, 72, name, address, size, offset, length, protection, protection, 0, 0)
    state = bytearray(272)
    struct.pack_into('<Q', state, 256, symbols['_start'])
    commands = (segment(b'__TEXT',base,text_bytes,0,text_bytes,5)+
                segment(b'__DATA',symbols['__bss_start'],end-symbols['__bss_start'],0,0,3)+
                struct.pack('<IIII',5,288,6,68)+state)
    image = bytearray(text_bytes)
    image[:32] = struct.pack('<8I',0xfeedfacf,0x100000c,0,2,3,len(commands),0,0)
    image[32:32+len(commands)] = commands
    image[4096:4096+len(code)] = code
    (output/'handoff-probe.macho').write_bytes(image)
    tree = ROOT/'artifacts/xnu-bootstrap/kernel.macho.adt'
    if args.owned_dram:tree=ROOT/'artifacts/xnu-owned-dram/kernel.macho.adt'
    if args.ramdisk:tree=ROOT/'artifacts/xnu-ramdisk-root-checkpoint/kernel.macho.adt'
    shutil.copyfile(tree, output/'handoff-probe.macho.adt')
    manifest = {'kind': 'synthetic Mach-O handoff test, NOT XNU', 'qemu': args.qemu,
                'entry_va': hex(symbols['_start']), 'image_end_va': hex(end),
                'macho_sha256': hashlib.sha256(image).hexdigest(),
                'adt_sha256': hashlib.sha256(tree.read_bytes()).hexdigest(),
                'writes_storage_after_ebs': False,
                'sources_sha256': {name: hashlib.sha256((source/name).read_bytes()).hexdigest()
                                   for name in ('Probe.c','Entry.S','link.ld','Base.h')},
                'compiler': run(clang,'--version').splitlines()[0], 'hardware_tested': False}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (output/'build.log').write_text(log)
    print(json.dumps(manifest,indent=2))


if __name__ == '__main__':
    main()
