#!/usr/bin/env python3
"""Accept physical X910 Power and keep serial diagnostics off native menus."""
from prepare_v24_native_menus import main as base,REPO,ROOT,replace
import shutil

def main():
    base()
    board=REPO/'Platforms/Samsung/gts9uPkg'
    memory=(board/'Library/MemoryMapLib/MemoryMapLib.c').read_text()
    if '{"Log Buffer",       0xA7605000, 0x00008000,' not in memory:
        raise RuntimeError('expected reserved log RAM region missing')
    p=board/'gts9u.dsc';text=p.read_text()
    if 'X910: log RAM is independent of autonomous recovery' not in text:
        old='''!if $(ENABLE_AUTONOMOUS_RECOVERY) == 1
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogBase|0xA7605000
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogSize|0x00008000
!else
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogBase|0
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogSize|0
!endif'''
        new='''  # X910: log RAM is independent of autonomous recovery; region already reserved.
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogBase|0xA7605000
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogSize|0x00008000'''
        text=replace(text,old,new);p.write_text(text)
    lib=REPO/'Silicon/Silicium/SiliciumPkg/Library/FrameBufferSerialPortLib'
    for folder in [lib,board/'Library/BringupBootManagerLib']:
        shutil.copy2(ROOT/'firmware/FrameBufferUiControl.h',folder/'FrameBufferUiControl.h')
    p=board/'Library/BringupBootManagerLib/BootManager.c';text=p.read_text()
    text=replace(text,'PlatformBootManagerBeforeConsole ()\n{',
                      'PlatformBootManagerBeforeConsole ()\n{\n  // Clear a UI flag left in retained RAM by a previous boot.\n  X910SetFrameBufferUiOwner (FALSE);')
    p.write_text(text)
    p=lib/'FrameBufferSerialPortLib.c';text=p.read_text()
    if 'X910FrameBufferUiOwned' not in text:
        text=replace(text,'#include "FrameBuffer.h"','#include "FrameBuffer.h"\n#include "FrameBufferUiControl.h"')
        text=replace(text,'  MirrorToPersistentLog (Buffer, NumberOfBytes);',
                          '  MirrorToPersistentLog (Buffer, NumberOfBytes);\n\n  // Native menus own the framebuffer; continue recording every diagnostic in RAM.\n  if (X910FrameBufferUiOwned ()) { return NumberOfBytes; }')
        p.write_text(text)
    p=board/'Library/BringupBootManagerLib/BootManagerLib.inf';text=p.read_text()
    text=replace(text,'[LibraryClasses]\n','[LibraryClasses]\n  CacheMaintenanceLib\n')
    text+='''
[FixedPcd]
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogBase
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferSerialLogSize
'''
    p.write_text(text)
    print('Power scan 0x80 accepted; shared UI ownership suppresses framebuffer serial rendering, retains all log bytes in reserved RAM')

if __name__=='__main__':main()
