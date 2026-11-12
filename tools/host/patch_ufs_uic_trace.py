#!/usr/bin/env python3
"""Add bounded read-only UIC failure diagnostics to the exact X910 v2 vendor PE."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE = 'a66334f394d9863822608c587951b6e4beff5fed5dbce7c4184e46965a08dd93'
START = 0x25100
CALLSITE = 0x10514


def corrected(data, trace):
    if hashlib.sha256(data).hexdigest() != PREIMAGE:
        raise ValueError('unknown v2 UFS image; refusing diagnostic patch')
    if data[CALLSITE:CALLSITE+4] != bytes.fromhex('92fcff97'):
        raise ValueError('original BL error reporter mismatch')
    if len(trace) > 0xe00 or any(data[START:START+len(trace)]):
        raise ValueError('diagnostic must fit unused executable .extra space')
    result = bytearray(data)
    result[START:START+len(trace)] = trace
    result[CALLSITE:CALLSITE+4] = struct.pack('<I', 0x94000000 | (((START-CALLSITE)//4) & 0x3ffffff))
    return bytes(result)


def main():
    binary = REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(binary.read_bytes()).hexdigest() in ('6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6','1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v14/v15 includes UIC trace; preserving v3 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() in {'b3cc782b255bfd8e0f0d17ef6da2737010283c6cf73bbfd6cd8b4da33f642c5e','9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05'}:
        print('Pinned v12 includes UIC trace; preserving v3 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() == '2fbb12edbade2d18f3f1807bc4e4a87439e0bb8258999df546708930625402ce':
        print('Pinned v11 already includes UIC trace; preserving v3 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() == 'caae7cdec867274940f35722ab92048bd1aa84a24ed4078718f9dc7b31095f35':
        print('Pinned v5 already includes UIC trace; preserving v3 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() == '7f8876c9e8c260dba6cfba9859e7fd3f3142682e5aa6ea51b9dc6ac543160d67':
        print('Pinned v4 already includes UIC trace; preserving v3 reference export')
        return
    with tempfile.TemporaryDirectory(prefix='x910-uic-trace-') as tmp:
        tmp = Path(tmp)
        subprocess.run(['aarch64-linux-gnu-as', str(ROOT/'firmware/UfsUicTrace.S'), '-o', str(tmp/'trace.o')], check=True)
        subprocess.run(['aarch64-linux-gnu-ld', '-Ttext=0x25100', '-e', 'ufs_uic_trace',
                        '--defsym=vendor_snprintf=0x143d4', '--defsym=vendor_log=0x198e0',
                        '--defsym=vendor_error=0xf75c', str(tmp/'trace.o'), '-o', str(tmp/'trace.elf')], check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy', '-O', 'binary', '--only-section=.text', str(tmp/'trace.elf'), str(tmp/'trace.bin')], check=True)
        trace = (tmp/'trace.bin').read_bytes()
    data = binary.read_bytes()
    # Reconstruct v2 only to recognize the exact idempotent result.
    restored = bytearray(data)
    restored[CALLSITE:CALLSITE+4] = bytes.fromhex('92fcff97')
    restored[START:START+len(trace)] = bytes(len(trace))
    if hashlib.sha256(restored).hexdigest() == PREIMAGE and data == corrected(bytes(restored), trace):
        print('UIC diagnostics already present')
    else:
        binary.write_bytes(corrected(data, trace))
    stage = ROOT/'artifacts/build'
    (stage/'UfsUicTrace.bin').write_bytes(trace)
    (stage/'UFSDxe-v3.efi').write_bytes(binary.read_bytes())
    print('UFSDxe v3 SHA256 '+hashlib.sha256(binary.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
