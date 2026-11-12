#!/usr/bin/env python3
"""Keep the X910 bring-up menu reachable while native RSC power-on is unresolved."""
from pathlib import Path
import shutil
from prepare_uefi import ROOT

REPO=Path('/home/agcar/unixnu-gts9u-20261022')

def main():
    platform=REPO/'Platforms/Samsung/gts9uPkg'
    removed=['Binaries/dm2q/QcomPkg/Drivers/RscDxe/RscDxe.inf',
             'gts9uPkg/Drivers/StorageProbeDxe/StorageProbeDxe.inf']
    for name in ['Include/DXE.inc','Include/APRIORI.inc','gts9u.dsc']:
        path=platform/name;text=path.read_text()
        text='\n'.join(line for line in text.split('\n') if not any(item in line for item in removed))
        path.write_text(text)
    # A board-owned copy leaves the shared library and its hotkey policy intact.
    source=REPO/'Silicon/Silicium/SiliciumPkg/Library/BootManagerLib'
    destination=platform/'Library/BringupBootManagerLib'
    destination.mkdir(parents=True,exist_ok=True)
    for name in ['BootManagerLib.inf','BootManager.c','BootManager.h','KeyCallback.c']:
        text=(source/name).read_text()
        if name=='BootManagerLib.inf':text=text.replace('BASE_NAME                      = BootManagerLib','BASE_NAME                      = X910BringupBootManagerLib')
        if name=='BootManager.c':
            old='  BootManagerFlag = EnterBootManager ();'
            if text.count(old)!=1:raise RuntimeError('unexpected shared menu implementation')
            text=text.replace(old,'  // X910 bring-up: enter the menu without needing an unvalidated key path.\n  BootManagerFlag = TRUE;')
            text=text.replace('  EfiBootManagerBoot           (&LoadOption);',
                              '  DEBUG ((DEBUG_ERROR, "X910 bringup: opening Boot Manager\\n"));\n  EfiBootManagerBoot           (&LoadOption);\n  DEBUG ((DEBUG_ERROR, "X910 bringup: Boot Manager returned: %r\\n", LoadOption.Status));')
        (destination/name).write_text(text)
    path=platform/'gts9u.dsc';text=path.read_text()
    override='  PlatformBootManagerLib|gts9uPkg/Library/BringupBootManagerLib/BootManagerLib.inf'
    if override not in text:
        text=text.replace('[LibraryClasses]\n','[LibraryClasses]\n'+override+'\n',1)
    path.write_text(text)
    print('X910-only menu enabled; RscDxe and legacy periodic StorageProbeDxe excluded; native UFS/Clock unchanged')

if __name__=='__main__':main()
