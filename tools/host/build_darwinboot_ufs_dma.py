"""DarwinBoot X910 UFS-DMA variant: the qualified owned-RAM trace loader plus a 256 KiB DMA block below 4 GiB.

Built from the exact sources of the owned-trace loader (artifacts/darwinboot-owned-trace: DarwinBoot.c and the normal
hand-off blob). Added: an optional /chosen/memory-map/X910UfsDma placeholder (16 zero bytes, accepted only inside
/chosen/memory-map, at most once). When present, Boot reserves 256 KiB with AllocateMaxAddress 0xffffffff as
EfiLoaderData (so it stays reserved after ExitBootServices and lies outside the kernel's window), zeroes it and writes
{address, bytes} into the copied tree. Without the placeholder nothing changes.
"""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REPO = Path('/home/agcar/unixnu-gts9u-20261022')
base = ROOT/'artifacts/darwinboot-owned-trace'
out = ROOT/'artifacts/darwinboot-ufs-dma'
out.mkdir(exist_ok=True)
package = REPO/'DarwinBootUfsDma'
shutil.copytree(REPO/'DarwinBootOwnedTrace', package, dirs_exist_ok=True)
c = (base/'DarwinBoot.c').read_text()


def replace(old, new):
    global c
    if c.count(old) != 1:
        raise SystemExit('Owned-trace DarwinBoot context changed: ' + old[:60])
    c = c.replace(old, new)


replace('STATIC\nBOOLEAN\nAdtNode (', 'STATIC UINTN mUfsDmaOffset = MAX_UINTN;\n\nSTATIC\nBOOLEAN\nAdtNode (')
replace('  UINTN  MemoryCandidate;\n', '  UINTN  MemoryCandidate;\n  UINTN  DmaCandidate;\n')
replace('  MemoryCandidate = MAX_UINTN;\n', '  MemoryCandidate = MAX_UINTN;\n  DmaCandidate = MAX_UINTN;\n')
replace('''    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "darwinboot-memory-size") == 0) {''',
        '''    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "X910UfsDma") == 0) {
      if ((DmaCandidate != MAX_UINTN) || (Length != 16)) { return FALSE; }
      DmaCandidate = *Offset;
    }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "darwinboot-memory-size") == 0) {''')
replace('''  if (MemoryCandidate != MAX_UINTN) {
    if ((Path != 1) || (*WindowSize != 0)) { return FALSE; }''', '''  if (DmaCandidate != MAX_UINTN) {
    if ((Path != 2) || (mUfsDmaOffset != MAX_UINTN)) { return FALSE; }
    mUfsDmaOffset = DmaCandidate;
  }
  if (MemoryCandidate != MAX_UINTN) {
    if ((Path != 1) || (*WindowSize != 0)) { return FALSE; }''')
replace('  UINTN                           AddonOffset;\n',
        '  UINTN                           AddonOffset;\n  EFI_PHYSICAL_ADDRESS            UfsDma;\n')
replace('  AddonOffset = MAX_UINTN;\n', '  AddonOffset = MAX_UINTN;\n  mUfsDmaOffset = MAX_UINTN;\n  UfsDma = 0;\n')
replace('''  if (OwnedDramBound) {
    Print (L"DARWINBOOT: owned DRAM base=0x%lx size=0x%lx\\n", Address, WindowSize);
  }
''', '''  if (OwnedDramBound) {
    Print (L"DARWINBOOT: owned DRAM base=0x%lx size=0x%lx\\n", Address, WindowSize);
  }
  if (mUfsDmaOffset != MAX_UINTN) {
    if ((U64 ((UINT8 *)Tree + mUfsDmaOffset) != 0) || (U64 ((UINT8 *)Tree + mUfsDmaOffset + 8) != 0)) {
      Status = EFI_COMPROMISED_DATA; goto Fail;
    }
    UfsDma = 0xFFFFFFFFULL;
    Status = gBS->AllocatePages (AllocateMaxAddress, EfiLoaderData, EFI_SIZE_TO_PAGES (SIZE_256KB), &UfsDma);
    if (EFI_ERROR (Status) || (UfsDma & EFI_PAGE_MASK) || (UfsDma + SIZE_256KB > SIZE_4GB)) {
      Print (L"X910 UFS DMA: no 256 KiB block below 4 GiB (%r)\\n", Status);
      if (!EFI_ERROR (Status)) { Status = EFI_OUT_OF_RESOURCES; }
      goto Fail;
    }
    ZeroMem ((VOID *)(UINTN)UfsDma, SIZE_256KB);
    Print (L"X910 UFS DMA: 0x%lx + 0x%lx\\n", UfsDma, (UINT64)SIZE_256KB);
  }
''')
replace('''  if (TrustCaches != NULL) {
    CopyMem ((VOID *)(UINTN)TrustCacheAddress, TrustCaches, TrustCacheSize);''', '''  if (UfsDma != 0) {
    WriteUnaligned64 ((UINT64 *)(UINTN)(TreeAddress + mUfsDmaOffset), UfsDma);
    WriteUnaligned64 ((UINT64 *)(UINTN)(TreeAddress + mUfsDmaOffset + 8), SIZE_256KB);
  }
  if (TrustCaches != NULL) {
    CopyMem ((VOID *)(UINTN)TrustCacheAddress, TrustCaches, TrustCacheSize);''')
(out/'DarwinBoot.c').write_text(c)
(package/'Driver/DarwinBoot.c').write_text(c)

normal = json.loads((base/'normal/manifest.json').read_text())
blob = (base/'normal/blob.bin').read_bytes()
if hashlib.sha256(blob).hexdigest() != normal['blob_sha256'] or normal['injected_fault']:
    raise SystemExit('Normal owned hand-off blob changed')
(package/'Driver/HandoffBlob.h').write_text('#define HANDOFF_IMAGE_BYTES ' + str(normal['image_bytes']) +
                                             '\nSTATIC CONST UINT8 mHandoffBlob[] = {\n' + ','.join(map(str, blob)) + '\n};\n')
inf = (package/'Driver/DarwinBoot.inf').read_text()
inf = inf.replace('BASE_NAME = DarwinBootOwnedTrace', 'BASE_NAME = DarwinBootUfsDma').replace(
    'B09F242C-CC9C-43A5-A3D8-D260A289A141', 'B09F242C-CC9C-43A5-A3D8-D260A289A142')
(package/'Driver/DarwinBoot.inf').write_text(inf)
(package/'DarwinBootUfsDma.dsc').write_text((REPO/'DarwinBootOwnedTrace/DarwinBootOwnedTrace.dsc').read_text().replace('DarwinBootOwnedTrace', 'DarwinBootUfsDma'))
(package/'DarwinBootOwnedTrace.dsc').unlink(missing_ok=True)
build = '''set -euo pipefail
repo=/home/agcar/unixnu-gts9u-20261022
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore:$repo/External/UniXNU"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p DarwinBootUfsDma/DarwinBootUfsDma.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4
'''
with (out/'build.log').open('w') as log:
    subprocess.run(['bash', '-c', build], stdout=log, stderr=subprocess.STDOUT, check=True)
driver = out/'DarwinBootUfsDma.efi'
shutil.copyfile(REPO/'Build/DarwinBootUfsDma/DEBUG_CLANGPDB/AARCH64/DarwinBootUfsDma.efi', driver)
manifest = dict(driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(), blob_sha256=normal['blob_sha256'],
                base_loader_sha256=normal['driver_sha256'], ufs_dma_bytes=0x40000, ufs_dma_below=0x100000000,
                memory_type='EfiLoaderData', placeholder='/chosen/memory-map/X910UfsDma')
(out/'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))
