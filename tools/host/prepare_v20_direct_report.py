#!/usr/bin/env python3
"""Launch the FV UFS report without BootManagerMenuApp's broad device connect."""
from prepare_v18_menu import main as base_menu,REPO
from prepare_uefi import ROOT
import shutil

BODY='''
  EFI_BOOT_MANAGER_LOAD_OPTION *Options;
  EFI_HANDLE ReportImage;
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  EFI_DEVICE_PATH_PROTOCOL *Node;
  EFI_STATUS Status;
  UINTN Count, Index;
  BOOLEAN Match;
  STATIC EFI_GUID ReportGuid = {0xbca70ba6, 0x14f4, 0x4b78, {0xa5,0xbc,0x68,0xdc,0x41,0x80,0x2a,0x26}};
  STATIC CHAR16 ReportMode[] = L"X910-REPORT-ONLY";

  (VOID)BootNext;
  UnregisterKeyCallback ();
  Options = EfiBootManagerGetLoadOptions (&Count, LoadOptionTypeBoot);
  for (Index = 0; Index < Count; Index++) {
    Match = FALSE;
    for (Node = Options[Index].FilePath; Node != NULL && !IsDevicePathEnd (Node); Node = NextDevicePathNode (Node)) {
      if ((DevicePathType (Node) == MEDIA_DEVICE_PATH) &&
          (DevicePathSubType (Node) == MEDIA_PIWG_FW_FILE_DP) &&
          (DevicePathNodeLength (Node) == sizeof (MEDIA_FW_VOL_FILEPATH_DEVICE_PATH)) &&
          CompareGuid (&((MEDIA_FW_VOL_FILEPATH_DEVICE_PATH *)Node)->FvFileName, &ReportGuid)) {
        Match = TRUE;
      }
    }
    if (!Match) { continue; }
    // Direct FV LoadImage/StartImage avoids the normal boot option's
    // ReadyToBoot events as well as the menu's controller connection sweep.
    DEBUG ((DEBUG_ERROR, "X910 bringup: starting direct UFS report\\n"));
    Status = gBS->LoadImage (FALSE, gImageHandle, Options[Index].FilePath,
                            NULL, 0, &ReportImage);
    EfiBootManagerFreeLoadOptions (Options, Count);
    if (!EFI_ERROR (Status)) {
      Status = gBS->HandleProtocol (ReportImage, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
      if (!EFI_ERROR (Status)) {
        Loaded->LoadOptions = ReportMode;
        Loaded->LoadOptionsSize = sizeof (ReportMode);
        Status = gBS->StartImage (ReportImage, NULL, NULL);
      }
      DEBUG ((DEBUG_ERROR, "X910 bringup: direct report returned: %r\\n", Status));
      gBS->UnloadImage (ReportImage);
    } else {
      DEBUG ((DEBUG_ERROR, "X910 bringup: report option failed: %r\\n", Status));
    }
    break;
  }
  if (Index == Count) {
    EfiBootManagerFreeLoadOptions (Options, Count);
    DEBUG ((DEBUG_ERROR, "X910 bringup: report FV option missing\\n"));
  }
  // A report or launch error stays visible; this diagnostic never falls
  // through into unrelated boot options or writable maintenance.
  gBS->SetWatchdogTimer (0, 0, 0, NULL);
  for (;;) { gBS->Stall (1000000); }
'''

def main():
    base_menu()
    platform=REPO/'Platforms/Samsung/gts9uPkg'
    for name in ['UfsBoot.c','UfsBoot.inf']:
        shutil.copy2(ROOT/'firmware'/name,platform/'Applications/UfsBoot'/name)
    folder=platform/'Library/BringupBootManagerLib'
    p=folder/'BootManager.c';text=p.read_text()
    signature='PlatformBootManagerPriorityBoot (IN OUT UINT16 **BootNext)'
    start=text.index('{',text.index(signature));depth=1;end=start+1
    while depth:
        if text[end]=='{':depth+=1
        elif text[end]=='}':depth-=1
        end+=1
    text=text[:start]+'{'+BODY+'}'+text[end:]
    text=text.replace('#include <Library/PcdLib.h>', '#include <Library/PcdLib.h>\n#include <Library/DevicePathLib.h>\n#include <Library/BaseMemoryLib.h>\n#include <Protocol/LoadedImage.h>')
    p.write_text(text)
    p=folder/'BootManagerLib.inf';text=p.read_text().replace('[LibraryClasses]\n','[LibraryClasses]\n  BaseMemoryLib\n').replace('[Protocols]\n','[Protocols]\n  gEfiLoadedImageProtocolGuid\n');p.write_text(text)
    print('X910 direct FV report-only launch enabled; no broad menu connection or OS launch')

if __name__=='__main__':main()
