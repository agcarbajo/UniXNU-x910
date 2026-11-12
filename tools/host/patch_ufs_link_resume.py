#!/usr/bin/env python3
"""Apply a state-checked Hibern8 resume and bounded transient peer retries."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
PREIMAGE = 'e33aae931800615655508660f6591084c04dac89663cb3592796e7d4eadb5eea'
START = 0x25400
CALLSITE = 0x12310


def corrected(data, wrapper):
    if hashlib.sha256(data).hexdigest() != PREIMAGE:
        raise ValueError('unknown v3 binary; refusing link-resume patch')
    if data[CALLSITE:CALLSITE+4] != bytes.fromhex('cffeff97'):
        raise ValueError('unexpected post-link call')
    if len(wrapper) > 0xc00 or any(data[START:START+len(wrapper)]):
        raise ValueError('wrapper must fit unused executable .extra space')
    result = bytearray(data)
    result[START:START+len(wrapper)] = wrapper
    result[CALLSITE:CALLSITE+4] = struct.pack('<I', 0x94000000 | (((START-CALLSITE)//4) & 0x3ffffff))
    return bytes(result)


def main():
    binary = REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if hashlib.sha256(binary.read_bytes()).hexdigest() in ('6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6','1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v14/v15 includes state-checked resume; preserving v4 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() in {'b3cc782b255bfd8e0f0d17ef6da2737010283c6cf73bbfd6cd8b4da33f642c5e','9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05'}:
        print('Pinned v12 includes state-checked resume; preserving v4 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() == '2fbb12edbade2d18f3f1807bc4e4a87439e0bb8258999df546708930625402ce':
        print('Pinned v11 already includes state-checked resume; preserving v4 reference export')
        return
    if hashlib.sha256(binary.read_bytes()).hexdigest() == 'caae7cdec867274940f35722ab92048bd1aa84a24ed4078718f9dc7b31095f35':
        print('Pinned v5 already includes state-checked resume; preserving v4 reference export')
        return
    with tempfile.TemporaryDirectory(prefix='x910-link-resume-') as tmp:
        tmp = Path(tmp)
        subprocess.run(['aarch64-linux-gnu-as', str(ROOT/'firmware/UfsLinkResume.S'), '-o', str(tmp/'resume.o')], check=True)
        symbols = {'vendor_snprintf':0x143d4, 'vendor_log':0x198e0, 'vendor_hibern8':0x1111c,
                   'vendor_peer_capability':0x11e4c, 'vendor_stall':0x19200, 'vendor_uic':0x10390}
        subprocess.run(['aarch64-linux-gnu-ld', '-Ttext=0x25400', '-e', 'ufs_link_resume',
                        *[f'--defsym={k}={v}' for k,v in symbols.items()],
                        str(tmp/'resume.o'), '-o', str(tmp/'resume.elf')], check=True)
        subprocess.run(['aarch64-linux-gnu-objcopy', '-O', 'binary', '--only-section=.text', str(tmp/'resume.elf'), str(tmp/'resume.bin')], check=True)
        wrapper = (tmp/'resume.bin').read_bytes()
    data = binary.read_bytes()
    restored = bytearray(data)
    restored[CALLSITE:CALLSITE+4] = bytes.fromhex('cffeff97')
    restored[START:START+len(wrapper)] = bytes(len(wrapper))
    if hashlib.sha256(restored).hexdigest() == PREIMAGE and data == corrected(bytes(restored), wrapper):
        print('State-checked resume already present')
    else:
        binary.write_bytes(corrected(data, wrapper))
    stage = ROOT/'artifacts/build'
    (stage/'UfsLinkResume.bin').write_bytes(wrapper)
    (stage/'UFSDxe-v4.efi').write_bytes(binary.read_bytes())
    print('UFSDxe v4 SHA256 '+hashlib.sha256(binary.read_bytes()).hexdigest())


if __name__ == '__main__': main()
