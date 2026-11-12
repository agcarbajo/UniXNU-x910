#!/usr/bin/env python3
"""Restore normal UFS boot; keep all Mass Storage launches manual."""
from prepare_v21_readonly_usb import main as base, REPO, ROOT
import shutil

def main():
    base()
    folder=REPO/'Platforms/Samsung/gts9uPkg/Library/BringupBootManagerLib'
    shutil.copy2(ROOT/'firmware/NormalBoot.h',folder/'NormalBoot.h')
    p=folder/'BootManager.c';text=p.read_text()
    signature='PlatformBootManagerPriorityBoot (IN OUT UINT16 **BootNext)'
    start=text.index('{',text.index(signature));depth=1;end=start+1
    while depth:
        if text[end]=='{':depth+=1
        elif text[end]=='}':depth-=1
        end+=1
    text=text[:start]+'''{
  (VOID)BootNext;
  UnregisterKeyCallback ();
  X910NormalBoot ();
}'''+text[end:]
    # Include after the original includes, before the function definitions.
    pos=text.rfind('#include ')
    pos=text.index('\n',pos)+1
    text=text[:pos]+'#include "NormalBoot.h"\n'+text[pos:]
    p.write_text(text)
    print('Normal UFS auto boot selected; FV apps in manual menu; no automatic USB export')

if __name__=='__main__':main()
