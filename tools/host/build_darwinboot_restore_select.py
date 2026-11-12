"""Build an isolated DarwinBoot copy with checked runtime ADT memory binding."""
from pathlib import Path
import shutil
import subprocess
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')
output=ROOT/'artifacts/darwinboot-owned-restore-select'
output.mkdir(parents=True,exist_ok=True)
package=REPO/'DarwinBootOwned'
source=ROOT/'sources/UniXNU/drivers/DarwinBoot/DarwinBootPkg/Driver'
shutil.copytree(source,package/'Driver',dirs_exist_ok=True)
shutil.copyfile(ROOT/'firmware/DarwinOwned/OwnedDram.h',package/'Driver/OwnedDram.h')
c=source.joinpath('DarwinBoot.c').read_text()
anchor='STATIC\nBOOLEAN\nValidTrustCaches'
assert c.count(anchor)==1
c=c.replace(anchor,'#include "OwnedDram.h"\n\n'+anchor)
c=c.replace('  BOOLEAN                         KeepPacked;', '  BOOLEAN                         KeepPacked;\n  BOOLEAN                         OwnedDramBound;')
anchor='  Status = AllocateWindow (&Kernel, WindowSize, &Address);\n  if (EFI_ERROR (Status)) { goto Fail; }'
assert c.count(anchor)==1
c=c.replace(anchor,anchor+'''
  if (!DarwinBindOwnedDram ((UINT8 *)Tree, TreeSize, Address, WindowSize, &OwnedDramBound)) {
    Status = EFI_COMPROMISED_DATA; goto Fail;
  }
  if (OwnedDramBound) {
    Print (L"DARWINBOOT: owned DRAM base=0x%lx size=0x%lx\\n", Address, WindowSize);
  }
''')
# Accept native original module versions 1/2 with their genuine entry sizes.
assert 'UINTN Entry;' in c
c=c.replace('  UINTN Entry;', '  UINTN Entry;\n  UINTN EntrySize;\n  UINT32 Version;')
c=c.replace('(End < Start) || (End - Start < 24) || (U32 (Data + Start) != 2)', '(End < Start) || (End - Start < 24)')
c=c.replace('    Entries = U32 (Data + Start + 20);', '    Version = U32 (Data + Start);\n    if ((Version != 1) && (Version != 2)) { return FALSE; }\n    EntrySize = (Version == 1) ? 22 : 24;\n    Entries = U32 (Data + Start + 20);')
c=c.replace('(End - Start - 24) / 24', '(End - Start - 24) / EntrySize').replace('24 + Entries * 24', '24 + Entries * EntrySize').replace('Entry * 24', 'Entry * EntrySize').replace('Hash - 24', 'Hash - EntrySize')
c=c.replace('loader v2 installed','loader v4 owned-DRAM TC1/TC2 installed')
# Selecting this explicit driver must not silently retain an older loader.
anchor = 'STATIC UNIXNU_LOADER_PROTOCOL mLoader = { UNIXNU_LOADER_REVISION, Boot };'
assert c.count(anchor)==1
c=c.replace(anchor, anchor+'\nSTATIC EFI_HANDLE mPriorLoaderHandle;\nSTATIC UNIXNU_LOADER_PROTOCOL *mPriorLoader;')
old='  return gBS->UninstallMultipleProtocolInterfaces (ImageHandle, &gUniXNULoaderProtocolGuid, &mLoader, NULL);'
new='''
  EFI_STATUS Status;
  if (ImageHandle != mImage) { return EFI_INVALID_PARAMETER; }
  if (mPriorLoader != NULL) {
    Status = gBS->ReinstallProtocolInterface (mPriorLoaderHandle, &gUniXNULoaderProtocolGuid, &mLoader, mPriorLoader);
    if (!EFI_ERROR (Status)) { mPriorLoader = NULL; mPriorLoaderHandle = NULL; }
    return Status;
  }
  return gBS->UninstallMultipleProtocolInterfaces (ImageHandle, &gUniXNULoaderProtocolGuid, &mLoader, NULL);
'''
assert c.count(old)==1
c=c.replace(old,new)
start=c.index('  EFI_LOADED_IMAGE_PROTOCOL *Loaded;\n  EFI_STATUS               Status;\n  VOID                     *Existing;')
c=c[:start]+'''
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  EFI_STATUS Status;
  EFI_HANDLE *Handles;
  UINTN Count;
  UNIXNU_LOADER_PROTOCOL *Existing;
  (VOID)SystemTable;
  Status = gBS->HandleProtocol (ImageHandle, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
  if (EFI_ERROR (Status)) { return Status; }
  Handles = NULL;
  Count = 0;
  Status = gBS->LocateHandleBuffer (ByProtocol, &gUniXNULoaderProtocolGuid, NULL, &Count, &Handles);
  if (Status == EFI_NOT_FOUND) {
    Status = gBS->InstallMultipleProtocolInterfaces (&ImageHandle, &gUniXNULoaderProtocolGuid, &mLoader, NULL);
  } else if (EFI_ERROR (Status)) {
    return Status;
  } else {
    if (Count != 1) { FreePool (Handles); return EFI_ACCESS_DENIED; }
    Status = gBS->HandleProtocol (Handles[0], &gUniXNULoaderProtocolGuid, (VOID **)&Existing);
    if (EFI_ERROR (Status) || Existing == NULL || Existing->Boot == NULL ||
        ((Existing->Revision != UNIXNU_LOADER_REVISION_1) && (Existing->Revision != UNIXNU_LOADER_REVISION))) {
      FreePool (Handles); return EFI_UNSUPPORTED;
    }
    Status = gBS->ReinstallProtocolInterface (Handles[0], &gUniXNULoaderProtocolGuid, Existing, &mLoader);
    if (!EFI_ERROR (Status)) { mPriorLoaderHandle = Handles[0]; mPriorLoader = Existing; }
    FreePool (Handles);
  }
  if (!EFI_ERROR (Status)) {
    mImage = ImageHandle;
    Loaded->Unload = Unload;
    Print (L"X910 RESTORE LOADER: TC1/TC2 active, prior=%u\\n", mPriorLoader != NULL ? 1U : 0U);
  }
  return Status;
}
'''
c=c.replace('  Print (L"DARWINBOOT: boot refused: %r; firmware retained\\n", Status);',
            '  gST->ConOut->ClearScreen (gST->ConOut);\n  Print (L"X910 RESTORE LOADER: boot refused: %r; firmware retained\\n", Status);\n  gBS->Stall (8000000);')

package.joinpath('Driver/DarwinBoot.c').write_text(c)
inf=(package/'Driver/DarwinBoot.inf').read_text().replace('BASE_NAME = DarwinBoot','BASE_NAME = DarwinBootOwned').replace('1B64AF87-8415-4B57-9B16-680D70913B9F','B09F242C-CC9C-43A5-A3D8-D260A289A13D')
package.joinpath('Driver/DarwinBoot.inf').write_text(inf)
dsc=(ROOT/'firmware/HandoffProbe/DarwinBootPortable.dsc').read_text().replace('DarwinBootPortable','DarwinBootOwned').replace('DarwinBootPkg/Driver/DarwinBoot.inf','DarwinBootOwned/Driver/DarwinBoot.inf')
package.joinpath('DarwinBootOwned.dsc').write_text(dsc)
script='''set -euo pipefail
repo=/home/agcar/unixnu-gts9u-20261022
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore:$repo/External/UniXNU"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p DarwinBootOwned/DarwinBootOwned.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4
'''
with (output/'build.log').open('w') as log:
    subprocess.run(['bash','-c',script],check=True,stdout=log,stderr=subprocess.STDOUT)
driver=output/'DarwinBootOwned.efi'
shutil.copyfile(REPO/'Build/DarwinBootOwned/DEBUG_CLANGPDB/AARCH64/DarwinBootOwned.efi',driver)
shutil.copyfile(package/'Driver/DarwinBoot.c',output/'DarwinBoot.c')
original=ROOT/'artifacts/handoff-probe/portable-loader/DarwinBoot.efi'
# Both drivers must contain the exact reviewed entry transition, independently
# of their PE relocation/layout changes. Compare its full 148-byte machine code.
def enter_bytes(path):
    b=path.read_bytes()
    # msr daifset,#15 followed by the identical green-bar and cache transition.
    prefix=bytes.fromhex('df4f03d5')
    matches=[b[i:i+148] for i in range(len(b)-148) if b[i:i+4]==prefix
             and hashlib.sha256(b[i:i+148]).hexdigest()=='2ce57cfcc58acdf9ff7ebc8071cd1c3a873bb9b8f2fdbfb0de922ed9b4217463']
    if len(matches)!=1:raise ValueError('Reviewed DarwinEnter machine code not found exactly once')
    return matches[0]
assert enter_bytes(driver)==enter_bytes(original)
manifest=dict(driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),
              darwin_enter_exact_machine_code_equal_to_v26=True,owned_dram_binding=True,
              physical_tested=False,qemu_tested=False,boot_image_written=False)
(output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(manifest,indent=2))
