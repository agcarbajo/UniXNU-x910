#!/usr/bin/env python3
"""Remove the unconditional post-link Hibern8-exit hook from the pinned vendor PE.

The original initialization calls 0x11e4c after LINK_STARTUP. The dm2q patch
redirects that call to .extra, which issues Hibern8 exit even on the newly
started link. Its error path also loses LR and loops at 0x25020. Restore only
the original call. Keep the independent Samsung sleep-to-wake changes intact.
This is an experimental X910 candidate, not proof of working hardware.
"""
import argparse
import hashlib
from pathlib import Path

PREIMAGE_SHA = 'f8c331b8a544f9422628186b480da5eb4fbfb3ffc0682213601692289469cc9a'
OFFSET = 0x12310  # Pinned PE has identical file offset and RVA here.
HOOK = bytes.fromhex('3c4b0014')
ORIGINAL_CALL = bytes.fromhex('cffeff97')


def corrected(data):
    if hashlib.sha256(data).hexdigest() != PREIMAGE_SHA:
        raise ValueError('unknown vendor UFS binary; refusing patch')
    if data[OFFSET:OFFSET+4] != HOOK:
        raise ValueError('post-link branch preimage mismatch')
    result = bytearray(data)
    result[OFFSET:OFFSET+4] = ORIGINAL_CALL
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, type=Path)
    args = parser.parse_args()
    repo = args.repo.resolve()
    if repo != Path('/home/agcar/unixnu-gts9u-20261022'):
        parser.error('patch only the isolated X910 build tree')
    target = repo/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    data = target.read_bytes()
    if hashlib.sha256(data).hexdigest() in ('6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6','1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f','1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a','fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61','2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'):
        print('Pinned v14/v15 includes post-link corrections')
        return
    if hashlib.sha256(data).hexdigest() in {'b3cc782b255bfd8e0f0d17ef6da2737010283c6cf73bbfd6cd8b4da33f642c5e','9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05'}:
        print('Pinned v12 queue handoff already includes post-link corrections')
        return
    if hashlib.sha256(data).hexdigest() == '2fbb12edbade2d18f3f1807bc4e4a87439e0bb8258999df546708930625402ce':
        print('Pinned v11 peer queue guard already includes post-link corrections')
        return
    if hashlib.sha256(data).hexdigest() == 'caae7cdec867274940f35722ab92048bd1aa84a24ed4078718f9dc7b31095f35':
        print('Pinned v5 refclk resume already present')
        return
    if hashlib.sha256(data).hexdigest() == '7f8876c9e8c260dba6cfba9859e7fd3f3142682e5aa6ea51b9dc6ac543160d67':
        print('Pinned v4 state-checked resume already present')
        return
    if hashlib.sha256(data).hexdigest() == 'e33aae931800615655508660f6591084c04dac89663cb3592796e7d4eadb5eea':
        print('Post-link hook already removed; pinned v3 UIC diagnostics present')
        return
    # Idempotent only for the exact single-instruction result.
    restored = bytearray(data)
    restored[OFFSET:OFFSET+4] = HOOK
    if data[OFFSET:OFFSET+4] == ORIGINAL_CALL and hashlib.sha256(restored).hexdigest() == PREIMAGE_SHA:
        print('Post-link hook already removed')
        return
    target.write_bytes(corrected(data))
    print('Restored BL 0x11e4c at RVA 0x12310; SHA256 '+hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
