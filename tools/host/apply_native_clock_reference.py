#!/usr/bin/env python3
"""Use the real ClockDxe/display-thread combination of upstream gts9wifi.

Preserves X910 memory map, panel, DTB, SMMU policy, USB and instrumented UFS.
No board firmware is copied from X710: the pinned Clock PE is identical to
the existing dm2q/X910 binary. Runtime compatibility still needs a test.
"""
from pathlib import Path
import hashlib
import shutil
from prepare_uefi import ROOT, replace_once

REPO = Path('/home/agcar/unixnu-gts9u-20261022')


def main():
    current=REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    if hashlib.sha256(current.read_bytes()).hexdigest()=='21e47f32b4c9bcc8db4cdbcac9fa3e0cfe29a40a94dec9fa855e3670c4a20cbd':
        print('Pinned v17 includes native Clock reference, display preservation and RSC trace')
        return

    platform = REPO/'Platforms/Samsung/gts9uPkg'
    native = 'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.inf'
    stub = 'gts9uPkg/Drivers/ClockStubDxe/ClockStubDxe.inf'
    probe = 'gts9uPkg/Drivers/NativeClockProbe/NativeClockProbe.inf'
    pe = REPO/'Binaries/dm2q/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    ref = ROOT/'sources/mu-gts9wifi-reference/gts9wifi/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi'
    expected = '46a5fe726e6c31177a99a17c40ccbcfbf15db038a633e262a331251c6a41dd01'
    known = {expected, '962fa6fe4699a2e613a00c0493099b6376299a468989eb0b3a150eea1b5bc636',
             'a75caf8d308e5e8ded70d480e992716a6e5c60f000daeb09eca58a6ac344cb50',
             '1adfceba780276df023175286651a3399717586ddc58d627dcaa2b9c88a0280b',
             '56fd878b62c3ee7fa72dab20cbafb80e6e343ed102aeb92741ddadad145a57f9'}
    if hashlib.sha256(pe.read_bytes()).hexdigest() not in known or hashlib.sha256(ref.read_bytes()).hexdigest() != expected:
        raise RuntimeError('upstream/native Clock identity mismatch')
    app = platform/'Drivers/NativeClockProbe'
    app.mkdir(parents=True,exist_ok=True)
    for name in ['NativeClockProbe.c','NativeClockProbe.inf']:
        shutil.copy2(ROOT/'firmware'/name, app/name)
    for name in ['gts9u.dsc','Include/DXE.inc','Include/APRIORI.inc']:
        path = platform/name
        text = path.read_text()
        if probe in text:
            if stub in text: raise RuntimeError('both native and stub providers present')
            continue
        if text.count(stub) != 1: raise RuntimeError(f'unexpected stub count in {path}')
        prefix = '  INF ' if name.endswith('.inc') else '  '
        text = text.replace(stub,native+'\n'+prefix+probe)
        if name.endswith('APRIORI.inc'):
            text = text.replace('  # stub preserves ABL\'s active clocks while publishing the complete protocol.',
                                '  # v6 tests the native ClockDxe with gts9wifi display-thread configuration.')
        path.write_text(text)
    config = platform/'Library/ConfigurationMapLib/ConfigurationMapLib.c'
    text = config.read_text()
    if '{"EnableDisplayThread", 0x0}' in text:
        text = text.replace('{"EnableDisplayThread", 0x0}','{"EnableDisplayThread", 0x1}')
    if '{"EnableDisplayThread", 0x1}' not in text or '{"EnableMultiThreading", 0x1}' not in text:
        raise RuntimeError('upstream native Clock thread prerequisites missing')
    text = text.replace('  // DEBUG text output and the vendor display worker otherwise race while\n  // ClockDxe reprograms display clocks, corrupting or freezing the framebuffer.',
                        '  // v6: match upstream gts9wifi native Clock/display-thread integration;\n  // physical X910 behavior must be tested.')
    config.write_text(text)
    print('Native ClockDxe and read-only boundary probe selected; display thread enabled')


if __name__ == '__main__': main()
