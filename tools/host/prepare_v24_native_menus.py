#!/usr/bin/env python3
"""Use native UniXNU and original UEFI menu, with hardware confirmation keys."""
from prepare_v23_storage_only import main as base,REPO,ROOT
import shutil

def replace(text,old,new):
    if text.count(old)!=1:raise RuntimeError('unexpected source context: '+old[:90])
    return text.replace(old,new)

def main():
    base()
    board=REPO/'Platforms/Samsung/gts9uPkg'
    folder=board/'Library/BringupBootManagerLib'
    shutil.copy2(ROOT/'firmware/NativeBoot.h',folder/'NativeBoot.h')
    p=folder/'BootManager.c';text=p.read_text()
    text=replace(text,'#include "NormalBoot.h"','#include "NativeBoot.h"')
    text=replace(text,'  UnregisterKeyCallback ();\n  X910NormalBoot ();',
                      '  BOOLEAN Maintenance = EnterBootManager ();\n  UnregisterKeyCallback ();\n  X910NativeBoot (Maintenance);')
    p.write_text(text)
    # Original menu rendering/HII is preserved. Avoid known unrelated probing
    # and reconnects solely to change graphics/text resolution.
    original=REPO/'Mu_Basecore/MdeModulePkg/Application/BootManagerMenuApp'
    menu=board/'Applications/NativeUefiMenu'
    menu.mkdir(parents=True,exist_ok=True)
    for source in original.iterdir():
        if source.is_file() and source.suffix in ['.c','.h','.inf','.uni']:
            shutil.copy2(source,menu/source.name)
    old='MdeModulePkg/Application/BootManagerMenuApp/BootManagerMenuApp.inf'
    new='gts9uPkg/Applications/NativeUefiMenu/BootManagerMenuApp.inf'
    for name in ['Extra.fdf.inc','SiliciumPkg.dsc.inc']:
        p=REPO/'Silicon/Silicium/SiliciumPkg'/name
        text=p.read_text()
        if old in text:text=replace(text,old,new)
        elif new not in text:raise RuntimeError('native menu component missing')
        p.write_text(text)
    p=menu/'BootManagerMenu.c';text=p.read_text()
    if 'X910 native UEFI: existing consoles and storage only' not in text:
        text=replace(text,'#include "BootManagerMenu.h"','#include "BootManagerMenu.h"\n#include "NativeMenuKeys.h"')
        text=replace(text,'  EfiBootManagerConnectAll ();\n  EfiBootManagerRefreshAllBootOption ();',
                          '  DEBUG ((DEBUG_ERROR, "X910 native UEFI: existing consoles and storage only\\n"));')
        text=text.replace('  BdsSetConsoleMode (TRUE);','  // X910: retain the inherited console mode.').replace('  BdsSetConsoleMode (FALSE);','  // X910: retain the inherited console mode.')
        text=replace(text,'    if (!EFI_ERROR (Status)) {\n      switch (Key.UnicodeChar)',
                          '    if (!EFI_ERROR (Status)) {\n      DEBUG ((DEBUG_ERROR, "X910 native UEFI key: scan=%x unicode=%x\\n", Key.ScanCode, Key.UnicodeChar));\n      X910NormalizeConfirmKey (&Key);\n      switch (Key.UnicodeChar)')
        # Registered platform FV utilities can start without ReadyToBoot or
        # broad device-path connection. Other boot options retain native flow.
        text=replace(text,'  UINTN  ItemNum;\n  UINTN  Index;',
                          '  UINTN  ItemNum;\n  UINTN  Index;\n  EFI_DEVICE_PATH_PROTOCOL *Node;\n  EFI_LOADED_IMAGE_PROTOCOL *Loaded;\n  EFI_HANDLE Image;\n  EFI_STATUS Status;\n  BOOLEAN IsFv;')
        text=replace(text,'      EfiBootManagerBoot (&BootOptions[Index]);','''      IsFv = FALSE;
      for (Node = BootOptions[Index].FilePath; Node != NULL && !IsDevicePathEnd (Node); Node = NextDevicePathNode (Node)) {
        if (DevicePathType (Node) == MEDIA_DEVICE_PATH && DevicePathSubType (Node) == MEDIA_PIWG_FW_FILE_DP) { IsFv = TRUE; }
      }
      if (IsFv) {
        Status = gBS->LoadImage (FALSE, gImageHandle, BootOptions[Index].FilePath, NULL, 0, &Image);
        if (!EFI_ERROR (Status)) {
          Status = gBS->HandleProtocol (Image, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
          if (!EFI_ERROR (Status)) {
            Loaded->LoadOptions = NULL;
            Loaded->LoadOptionsSize = 0;
            Status = gBS->StartImage (Image, NULL, NULL);
          } else { gBS->UnloadImage (Image); }
        }
        BootOptions[Index].Status = Status;
      } else { EfiBootManagerBoot (&BootOptions[Index]); }''')
        p.write_text(text)
        p=menu/'BootManagerMenuApp.inf';text=p.read_text();text=replace(text,'[Protocols]\n','[Protocols]\n  gEfiLoadedImageProtocolGuid\n');p.write_text(text)
    for dest in [menu,REPO/'Silicon/Qualcomm/QcomPkg/Applications/MassStorage']:
        shutil.copy2(ROOT/'firmware/NativeMenuKeys.h',dest/'NativeMenuKeys.h')
    unix=REPO/'External/UniXNU/UniXNUPkg/Library/UniXNULib'
    shutil.copy2(ROOT/'firmware/NativeMenuKeys.h',unix/'NativeMenuKeys.h')
    p=unix/'Menu.c';text=p.read_text()
    if 'X910 native key:' not in text:
        text=replace(text,'#include "Internal.h"','#include "Internal.h"\n#include "NativeMenuKeys.h"')
        text=replace(text,'      if (!UserActive) {',
                          '      UniXNULog ("X910 native key: scan=%x unicode=%x", Key.ScanCode, Key.UnicodeChar);\n      X910NormalizeConfirmKey (&Key);\n      if (!UserActive) {')
        # Confirmation dialogs use the same Power/Enter interpretation.
        text=replace(text,'    if ((Key.UnicodeChar == CHAR_CARRIAGE_RETURN) || (Key.UnicodeChar == CHAR_LINEFEED)) {',
                          '    X910NormalizeConfirmKey (&Key);\n    if ((Key.UnicodeChar == CHAR_CARRIAGE_RETURN) || (Key.UnicodeChar == CHAR_LINEFEED)) {')
        p.write_text(text)
    p=unix/'Config.c';text=p.read_text()
    if 'X910: keep native fallback visible' not in text:
        text=replace(text,'  "timeout = 10\\n"\n  "rotate = 2\\n"',
                          '  // X910: keep native fallback visible when no OS payload exists.\n  "timeout = -1\\n"\n  "rotate = 0\\n"')
        p.write_text(text)
    print('Native UniXNU default after UFS discovery; native UEFI maintenance on return; no provisional menu; Power scan normalization')

if __name__=='__main__':main()
