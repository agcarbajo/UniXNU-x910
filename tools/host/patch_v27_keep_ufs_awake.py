#!/usr/bin/env python3
"""v27: keep the UFS device powered at ExitBootServices, as the original UFSDxe already does for Windows.

UFSDxe registers an ExitBootServices group event (gEfiEventExitBootServicesGuid 27abf055-...; notify RVA 0x46b0).
It syncs the cache of every LUN, reads the "OsTypeString" configuration (= PcdPlatformType, "LA" on this build) and
compares it with "WP" (AsciiStrCmp at 0x8044). Only when it differs does it run ufs_set_device_mode(POWERDOWN)
(START STOP UNIT power condition 3 to W-LUN 0xd0), close the device and power it down.
Hardware 2026-10-26: that command is the UEFI's last UFS command before DarwinBoot's hand-off; afterwards the device
no longer acknowledges link frames (UECDL TCx replay timer) and XNU's NativeUfs cannot reach it.

The patch changes one instruction: RVA 0x4754 `cbz x0, 0x4784` -> `b 0x4784`, i.e. the existing "OsTypeString is
WP" path (log, return) is always taken. The cache sync before it still runs. PcdPlatformType and every other
driver are unchanged. PE checksum recomputed.
"""
import hashlib
import json
import struct

from patch_v17_storage_clock import checksum, ROOT, REPO

PREIMAGE = '2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c'   # v19 UFSDxe, embedded in v26
SITE = 0x4754
CBZ = 0xb4000180          # cbz x0, +0x30 (-> 0x4784, "OsTypeString is WP")
BRANCH = 0x1400000c       # b   +0x30


def patched(data):
    if hashlib.sha256(data).hexdigest() != PREIMAGE:
        raise ValueError('unknown UFSDxe preimage')
    if struct.unpack_from('<I', data, SITE)[0] != CBZ:
        raise ValueError('exit-handler OS type branch not found at RVA 0x4754')
    if struct.unpack_from('<I', data, 0x4750)[0] != 0x94000000 | ((0x8044 - 0x4750) // 4):
        raise ValueError('expected bl AsciiStrCmp before the branch')
    out = bytearray(data)
    struct.pack_into('<I', out, SITE, BRANCH)
    return checksum(out)


def main():
    stage = ROOT/'artifacts/build'
    before = (stage/'UFSDxe-v19.efi').read_bytes()
    result = patched(before)
    target = REPO/'Binaries/dm2q/QcomPkg/Drivers/UFSDxe/UFSDxe.patched.efi'
    if target.read_bytes() not in (before, result):
        raise RuntimeError('unexpected UFSDxe state in the Mu tree')
    target.write_bytes(result)
    (stage/'UFSDxe-v27.efi').write_bytes(result)
    diff = [i for i, (a, b) in enumerate(zip(before, result)) if a != b]
    info = {'input_sha256': PREIMAGE, 'output_sha256': hashlib.sha256(result).hexdigest(),
            'changed_offsets': [hex(i) for i in diff],
            'change': 'RVA 0x4754 cbz x0,0x4784 -> b 0x4784: ExitBootServices always takes the existing WP path; '
                      'no SSU POWERDOWN/close/power-off at hand-off; LUN cache sync retained',
            'hardware_validation': 'pending'}
    (stage/'UfsKeepAwake.json').write_text(json.dumps(info, indent=2) + '\n')
    print(json.dumps(info, indent=2))


if __name__ == '__main__':
    main()
