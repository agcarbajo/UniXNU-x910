#!/usr/bin/env python3
"""Synchronize reviewed local source fixes into the already isolated tree."""
from pathlib import Path
import shutil
from prepare_uefi import ROOT, replace_once

repo = Path('/home/agcar/unixnu-gts9u-20261022')
assert (repo / 'x910-ufs-overlay.json').is_file()
platform = repo / 'Platforms/Samsung/gts9uPkg'
shutil.copy2(ROOT / 'firmware/MassStorage.c', repo / 'Silicon/Qualcomm/QcomPkg/Applications/MassStorage/MassStorage.c')
shutil.copy2(ROOT / 'firmware/UfsClockSupport.h', platform / 'Drivers/ClockStubDxe/UfsClockSupport.h')
for name in ['UfsBoot.c', 'UfsBoot.inf']:
    shutil.copy2(ROOT/'firmware'/name, platform/'Applications/UfsBoot'/name)
clock = platform / 'Drivers/ClockStubDxe/ClockStubDxe.c'
if 'MmioRead32 (UfsClockRegister (Id))' not in clock.read_text():
    replace_once(clock, '  if (ClockStubIsSdcc2Ahb (Id)) {\n    *Active',
                 '  if (UfsClockRegister (Id) != 0) {\n    *Active = (BOOLEAN)((MmioRead32 (UfsClockRegister (Id)) & BIT0) != 0);\n    return EFI_SUCCESS;\n  }\n  if (ClockStubIsSdcc2Ahb (Id)) {\n    *Active')
print('Isolated tree synchronized')
