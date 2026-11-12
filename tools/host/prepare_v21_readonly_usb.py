#!/usr/bin/env python3
"""Directly launch a distinct, automatic, read-only UFS USB diagnostic."""
from prepare_v20_direct_report import main as base_report,REPO,ROOT
import shutil

GUID='31CA2BD5-5EC4-46A3-AAD4-AA21A445E4F8'
C_GUID='{0x31ca2bd5, 0x5ec4, 0x46a3, {0xaa,0xd4,0xaa,0x21,0xa4,0x45,0xe4,0xf8}}'

def main():
    base_report()
    app=REPO/'Silicon/Qualcomm/QcomPkg/Applications/MassStorage'
    for name in ['MassStorage.c','MassStorageReadOnly.c','ReadOnlyBlockIo.h']:
        shutil.copy2(ROOT/'firmware'/name,app/name)
    text=(app/'MassStorage.inf').read_text()
    text=text.replace('BASE_NAME                      = MassStorage','BASE_NAME                      = X910MassStorageReadOnly')
    text=text.replace('FB14ECD8-9432-48B8-A692-AE4BC19D568B',GUID)
    text=text.replace('  MassStorage.c','  MassStorageReadOnly.c')
    (app/'MassStorageReadOnly.inf').write_text(text)
    platform=REPO/'Platforms/Samsung/gts9uPkg'
    inf='QcomPkg/Applications/MassStorage/MassStorageReadOnly.inf'
    p=platform/'Include/DXE.inc';text=p.read_text()
    if inf not in text:text+='\n  INF '+inf+'\n'
    p.write_text(text)
    p=platform/'gts9u.dsc';text=p.read_text()
    if inf not in text:text+='\n[Components]\n  '+inf+'\n'
    p.write_text(text)
    p=REPO/'Silicon/Qualcomm/QcomPkg/Library/PlatformBootOptionsLib/PlatformBootOptions.c';text=p.read_text()
    if 'mMsdReadOnly' not in text:
        text=text.replace('VOID GetPlatformBootOptions', 'STATIC EFI_GUID mMsdReadOnly = '+C_GUID+';\n\nVOID GetPlatformBootOptions')
        text=text.replace('AllocateZeroPool (3 *','AllocateZeroPool (4 *').replace('*BootOptionCount = 3;','*BootOptionCount = 4;')
        text=text.replace('  Options[2].AppGuid = &mMsd;', '  Options[2].AppGuid = &mMsd;\n  Options[3].AppName = L"X910 USB read-only probe";\n  Options[3].AppGuid = &mMsdReadOnly;')
    p.write_text(text)
    p=platform/'Library/BringupBootManagerLib/BootManager.c';text=p.read_text()
    text=text.replace('{0xbca70ba6, 0x14f4, 0x4b78, {0xa5,0xbc,0x68,0xdc,0x41,0x80,0x2a,0x26}}',C_GUID)
    text=text.replace('X910-REPORT-ONLY','X910-MSD-READONLY').replace('starting direct UFS report','starting read-only USB probe')
    # An unsuccessful stop can leave protocol references to static RO proxies.
    # Keep this application's image resident on every return/error path.
    text=text.replace('      gBS->UnloadImage (ReportImage);','      // Retain the probe image: backend assignments may still reference its RO proxies.')
    p.write_text(text)
    print('Distinct RO USB FV application selected; six/eight discovered LUNs via write-blocking proxies; probe image retained on errors')

if __name__=='__main__':main()
