"""DarwinBoot X910 arm64e variant: the qualified UFS-DMA loader plus what an iPadOS 27 kernel needs.

Source: artifacts/darwinboot-ufs-dma/DarwinBoot.c (the loader installed on the ESP, driver ef349c1e...).
Changes, each applied once against checked context:
1. Kernel parser from upstream DarwinBoot 3c75734 (ParseKernelHeader + MH_FILESET ParseKernel): accepts
   cpusubtype 0 or 2 (arm64e) and a fileset whose com.apple.kernel entry matches the root LC_UNIXTHREAD.
   For a plain MH_EXECUTE arm64 kernel (iOS 17) the checks are the same as before.
2. Optional unattended-return arming, only when the boot arguments ask for it (no current menu entry does):
   - x910-loader-misc=1: before ExitBootServices write "boot-recovery" into the bootloader message of the
     GPT partition named "misc" (exactly one, 1 MiB of 4 KiB blocks, first 2048 bytes zero as measured, or
     already holding this same message), then read it back. Any later reset lands in TWRP, which clears it.
     This is the same write the iOS 17 kernel's x910-return-twrp makes (ci/x910-native-ufs-return.py).
   - x910-loader-wdt=<60..600>: arm the Gunyah watchdog (SMCCC 0x86000005..8, as that kernel does) for that many
     seconds, never pinged by the loader. Only armed after misc was armed by this loader, so that a bite
     cannot restart into the same menu entry. A bite has not been observed on hardware yet.
   If misc arming fails without a watchdog request, the kernel boots anyway (a refused boot leaves the menu waiting
   for a key forever, and the iOS 17 kernel has its own return). With a watchdog request the boot is refused.
The hand-off blob, owned-RAM binding, UFS DMA block and every other path are unchanged.
Writes artifacts/darwinboot-arm64e/DarwinBoot.c; with X910_UEFI_REPO set, also the package and the .efi.
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
base = ROOT/'artifacts/darwinboot-ufs-dma'
out = ROOT/'artifacts/darwinboot-arm64e-q3'
UPSTREAM = Path(os.environ.get('X910_DARWINBOOT_3C75734',
                               Path.home()/'x910-build/27/UniXNU-ipados27/drivers/DarwinBoot/DarwinBootPkg/Driver/DarwinBoot.c'))
out.mkdir(exist_ok=True)
c = (base/'DarwinBoot.c').read_text()
up = UPSTREAM.read_text()


def replace(old, new):
    global c
    if c.count(old) != 1:
        raise SystemExit('UFS-DMA DarwinBoot context changed: ' + old[:70])
    c = c.replace(old, new)


def between(text, start, end):
    if text.count(start) != 1:
        raise SystemExit('Upstream 3c75734 context changed: ' + start[:70])
    a = text.index(start)
    b = text.index(end, a) + len(end)
    return text[a:b]


# 1. Parser.
old_start = 'STATIC\nEFI_STATUS\nParseKernel (CONST UINT8 *Data, UINTN Size, KERNEL *Kernel)\n{'
old = between(c, old_start, '      (Kernel->End - Kernel->Base > WINDOW_SIZE - SIZE_2MB)) { return EFI_LOAD_ERROR; }\n  return EFI_SUCCESS;\n}\n')
new = between(up, 'STATIC\nEFI_STATUS\nParseKernelHeader (CONST UINT8 *Data, UINTN Size, UINTN Header, KERNEL *Kernel)\n{',
              '  return Found ? EFI_SUCCESS : EFI_LOAD_ERROR;\n}\n')
if new.count('ParseKernelHeader (Data, Size, 0, Kernel)') != 1 or 'MH_FILESET' in old:
    raise SystemExit('Unexpected parser shape')
replace(old, new)

# 2. Return arming.
replace('#include <Protocol/SimpleFileSystem.h>\n',
        '#include <Protocol/SimpleFileSystem.h>\n#include <Protocol/BlockIo.h>\n#include <Protocol/PartitionInfo.h>\n')
helpers = r'''
//
// X910 unattended return (see tools/build_darwinboot_arm64e.py). Off unless the boot arguments ask for it.
//
STATIC
BOOLEAN
X910Arg (CONST CHAR8 *CommandLine, CONST CHAR8 *Name, UINTN *Value)
{
  UINTN  Length;
  UINTN  Index;
  UINTN  Number;

  Length = AsciiStrLen (Name);
  for (Index = 0; CommandLine[Index] != 0; Index++) {
    if (((Index == 0) || (CommandLine[Index - 1] == ' ')) && (AsciiStrnCmp (CommandLine + Index, Name, Length) == 0) &&
        (CommandLine[Index + Length] == '=')) {
      Number = 0;
      for (Index += Length + 1; (CommandLine[Index] >= '0') && (CommandLine[Index] <= '9'); Index++) {
        if (Number > 100000) { return FALSE; }
        Number = Number * 10 + (CommandLine[Index] - '0');
      }
      if ((CommandLine[Index] != 0) && (CommandLine[Index] != ' ')) { return FALSE; }
      *Value = Number;
      return TRUE;
    }
  }
  return FALSE;
}

STATIC
UINT64
X910Smc (UINT64 Function, UINT64 A1, UINT64 A2)
{
  register UINT64 X0 __asm__ ("x0") = Function;
  register UINT64 X1 __asm__ ("x1") = A1;
  register UINT64 X2 __asm__ ("x2") = A2;
  register UINT64 X3 __asm__ ("x3") = 0;
  __asm__ volatile ("smc #0" : "+r" (X0), "+r" (X1), "+r" (X2), "+r" (X3) :: "memory", "x4", "x5", "x6", "x7", "x8", "x9",
                    "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17");
  return X0;
}

STATIC
EFI_STATUS
X910ArmMisc (VOID)
{
  EFI_STATUS                   Status;
  EFI_HANDLE                   *Handles;
  UINTN                        Count;
  UINTN                        Index;
  UINTN                        Found;
  EFI_PARTITION_INFO_PROTOCOL  *Info;
  EFI_BLOCK_IO_PROTOCOL        *BlockIo;
  EFI_BLOCK_IO_PROTOCOL        *Misc;
  UINT8                        *Block;
  UINT8                        *Check;
  UINTN                        Byte;
  BOOLEAN                      Empty;
  BOOLEAN                      Armed;

  Handles = NULL;
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiPartitionInfoProtocolGuid, NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) { return Status; }
  Found = 0;
  Misc = NULL;
  for (Index = 0; Index < Count; Index++) {
    if (EFI_ERROR (gBS->HandleProtocol (Handles[Index], &gEfiPartitionInfoProtocolGuid, (VOID **)&Info)) ||
        (Info->Type != PARTITION_TYPE_GPT) || (StrCmp (Info->Info.Gpt.PartitionName, L"misc") != 0)) { continue; }
    if (EFI_ERROR (gBS->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid, (VOID **)&BlockIo))) { continue; }
    Found++;
    Misc = BlockIo;
  }
  FreePool (Handles);
  if (Found != 1) { Print (L"X910 LOADER RETURN: %lu misc partitions\n", (UINT64)Found); return EFI_NOT_FOUND; }
  if ((Misc->Media->BlockSize != 4096) || (Misc->Media->LastBlock != 255) || Misc->Media->ReadOnly) {
    Print (L"X910 LOADER RETURN: misc geometry %u/%lu\n", Misc->Media->BlockSize, Misc->Media->LastBlock);
    return EFI_UNSUPPORTED;
  }
  Block = AllocateZeroPool (2 * 4096);
  if (Block == NULL) { return EFI_OUT_OF_RESOURCES; }
  Check = Block + 4096;
  Status = Misc->ReadBlocks (Misc, Misc->Media->MediaId, 0, 4096, Block);
  if (EFI_ERROR (Status)) { FreePool (Block); return Status; }
  Empty = TRUE;
  for (Byte = 0; Byte < 2048; Byte++) {
    if (Block[Byte] != 0) { Empty = FALSE; }
  }
  Armed = (CompareMem (Block, "boot-recovery", 14) == 0) && (CompareMem (Block + 64, "recovery\n", 10) == 0);
  if (!Empty && !Armed) { FreePool (Block); Print (L"X910 LOADER RETURN: misc not empty\n"); return EFI_ACCESS_DENIED; }
  if (!Armed) {
    CopyMem (Block, "boot-recovery", 13);
    CopyMem (Block + 64, "recovery\n", 9);
    Status = Misc->WriteBlocks (Misc, Misc->Media->MediaId, 0, 4096, Block);
    if (!EFI_ERROR (Status)) { Status = Misc->FlushBlocks (Misc); }
    if (EFI_ERROR (Status)) { FreePool (Block); return Status; }
  }
  Status = Misc->ReadBlocks (Misc, Misc->Media->MediaId, 0, 4096, Check);
  if (!EFI_ERROR (Status) && (CompareMem (Check, Block, 4096) != 0)) { Status = EFI_DEVICE_ERROR; }
  FreePool (Block);
  return Status;
}

STATIC
EFI_STATUS
X910ArmReturn (CONST CHAR8 *CommandLine)
{
  EFI_STATUS  Status;
  UINTN       MiscWanted;
  UINTN       Seconds;
  UINT64      Result;

  MiscWanted = 0;
  Seconds = 0;
  (VOID)X910Arg (CommandLine, "x910-loader-misc", &MiscWanted);
  if (X910Arg (CommandLine, "x910-loader-wdt", &Seconds) && ((Seconds < 60) || (Seconds > 600) || (MiscWanted != 1))) {
    Print (L"X910 LOADER RETURN: watchdog needs misc and 60..600 s\n");
    return EFI_INVALID_PARAMETER;
  }
  if (MiscWanted != 1) { return EFI_SUCCESS; }
  Status = X910ArmMisc ();
  Print (L"X910 LOADER RETURN: misc %r\n", Status);
  // A refused boot leaves UniXNU's menu waiting for a key forever (negative timeout with an input device present), which
  // nobody may be there to press. Without a watchdog request the kernel keeps its own return path: boot it anyway.
  if (EFI_ERROR (Status) && (Seconds == 0)) {
    Print (L"X910 LOADER RETURN: misc not armed; booting without the loader's return\n");
    return EFI_SUCCESS;
  }
  if (EFI_ERROR (Status) || (Seconds == 0)) { return Status; }
  Result = X910Smc (0x86000006, 0, 0);
  if (Result != 0) { Print (L"X910 LOADER RETURN: watchdog status 0x%lx\n", Result); return EFI_UNSUPPORTED; }
  (VOID)X910Smc (0x86000005, 2, 0);
  Result = X910Smc (0x86000008, Seconds * 1000, Seconds * 1000);
  if (Result != 0) { Print (L"X910 LOADER RETURN: watchdog time 0x%lx\n", Result); return EFI_UNSUPPORTED; }
  Result = X910Smc (0x86000005, 3, 0);
  Print (L"X910 LOADER RETURN: watchdog %lu s 0x%lx\n", (UINT64)Seconds, Result);
  return (Result == 0) ? EFI_SUCCESS : EFI_UNSUPPORTED;
}

'''
replace('STATIC\nEFI_STATUS\nEFIAPI\nBoot (\n', helpers + 'STATIC\nEFI_STATUS\nEFIAPI\nBoot (\n')
# Arm last, once every input has been read and validated and just before the memory map / ExitBootServices.
replace('  Root->Close (Root); Root = NULL;\n  Status = GetMap (&Map, &Capacity, &MapSize, &Key, &Stride);\n',
        '  Root->Close (Root); Root = NULL;\n  Status = X910ArmReturn (CommandLine);\n  if (EFI_ERROR (Status)) { goto Fail; }\n'
        '  Status = GetMap (&Map, &Capacity, &MapSize, &Key, &Stride);\n')
# apps2: the owner addon may carry an app bundle (Geometry Dash, 162 MB): the addon read limit rises from 64 MiB to 512 MiB.
replace('  Status = ReadFile (Root, TreePath, SIZE_64MB, &Addon, &AddonSize);\n', '  Status = ReadFile (Root, TreePath, SIZE_512MB, &Addon, &AddonSize);\n')
# ram1 (2026-11-08): the owned window falls back to the largest conventional run when the ADT asks for more than one run holds
# (bl10 asked 8 GiB: "returned: Out", the menu waited for a key). The fallback keeps the same alignment, rounds down to 256 MiB, never
# goes over the request nor under 6 GiB (the size proven since iOS 17), and the window's real size is what DarwinBindOwnedDram writes.
replace('AllocateWindow (KERNEL *Kernel, UINT64 WindowSize, EFI_PHYSICAL_ADDRESS *Address)\n{',
        'AllocateWindow (KERNEL *Kernel, UINT64 *WindowSizeInOut, EFI_PHYSICAL_ADDRESS *Address)\n{\n  UINT64                WindowSize = *WindowSizeInOut;')
replace("""    if (!EFI_ERROR (Status)) { *Address = Candidate; break; }
  }
  if (EFI_ERROR (Status)) {
    CHAR16 Line[96];""", """    if (!EFI_ERROR (Status)) { *Address = Candidate; break; }
  }
  if (EFI_ERROR (Status) && (BestBytes != 0)) {
    UINT64 Fit;
    Candidate = ALIGN_VALUE (BestStart, BLOCK_SIZE) + (Kernel->Base & (BLOCK_SIZE - 1));
    if ((Candidate >= BestStart) && (BestStart + BestBytes > Candidate)) {
      Fit = (BestStart + BestBytes - Candidate) & ~((UINT64)SIZE_256MB - 1);
      if (Fit > WindowSize) { Fit = WindowSize; }
      if ((Fit >= 0x180000000ULL) && DarwinWindowSizeValid (Fit)) {
        Status = gBS->AllocatePages (AllocateAddress, EfiLoaderCode, EFI_SIZE_TO_PAGES (Fit), &Candidate);
        if (!EFI_ERROR (Status)) { *Address = Candidate; *WindowSizeInOut = Fit; }
      }
    }
  }
  if (EFI_ERROR (Status)) {
    CHAR16 Line[96];""")
replace('  Status = AllocateWindow (&Kernel, WindowSize, &Address);\n', '  Status = AllocateWindow (&Kernel, &WindowSize, &Address);\n')

# quiet1 (2026-11-09, owner: less boot text): the bring-up DEBUG lines of this driver are left out, the informational Print lines go,
# and the boot screen is cleared before the hand-off (the UniXNU menu and its text no longer stay behind the kernel). Error messages
# (boot refused, misc/watchdog refusals, file limits) are unchanged.
replace('#include "HandoffBlob.h"\n', '#include "HandoffBlob.h"\n#undef DEBUG\n#define DEBUG(Expression) do { } while (FALSE)\n')
replace('  Print (L"X910 LOADER RETURN: misc %r\\n", Status);\n', '  if (EFI_ERROR (Status)) { Print (L"X910 LOADER RETURN: misc %r\\n", Status); }\n')
for line in ['  Print (L"X910 LOADER RETURN: watchdog %lu s 0x%lx\\n", (UINT64)Seconds, Result);\n',
             '  Print (L"X910 OWNED HANDOFF: pa=0x%lx bytes=0x%lx\\n", TrampolineAddress, (UINT64)HANDOFF_IMAGE_BYTES);\n',
             '  Print (L"DARWINBOOT: inputs validated; exiting boot services\\n");\n']:
    replace(line, '')
for line in ['    Print (L"DARWINBOOT: owned DRAM base=0x%lx size=0x%lx\\n", Address, WindowSize);\n',
             '    Print (L"X910 UFS DMA: 0x%lx + 0x%lx\\n", UfsDma, (UINT64)SIZE_256KB);\n',
             '  Print (L"DARWINBOOT: ARM64 va=0x%lx pa=0x%lx args=0x%lx entry=0x%lx owned=0x%lx\\n",\n         Kernel.Base, Address, ArgsAddress, Address + Kernel.Entry - Kernel.Base, (UINT64)WindowSize);\n',
             '  Print (L"DARWINBOOT: video base=0x%lx display=%lu row=%lu width=%lu height=%lu depth=%lu\\n",\n         Video[0], Video[1], Video[2], Video[3], Video[4], Video[5]);\n',
             '    Print (L"X910 RESTORE LOADER: TC1/TC2 active, prior=%u\\n", mPriorLoader != NULL ? 1U : 0U);\n']:
    replace(line, '')
replace('  Status = X910ArmReturn (CommandLine);\n', '  gST->ConOut->ClearScreen (gST->ConOut);\n  Status = X910ArmReturn (CommandLine);\n')

# ram2 (2026-11-10): one window over two conventional runs whose gap holds only EfiReservedMemoryType descriptors. On the X910 the
# UEFI's static map reserves "High RBIN Reserved" [0x9e0000000, +0x1f400000): plain DDR that Android's ABL hands to Samsung's RBIN
# allocator (TWRP's /proc/iomem lists it inside System RAM, not no-map), between the free runs [0x8c0000000, 0x9e0000000) and
# [0x9ff400000, ~0xbe68a0000). Tried only when no single run holds the request, before the largest-run fallback; the window must
# hold more than that run would, the lower run must take at least 1 GiB (everything the loader places sits at the window's start)
# and the gap at most 1 GiB. Both runs are allocated; the gap is not (UEFI never uses reserved memory). Any refusal falls through.
replace("""  if (EFI_ERROR (Status) && (BestBytes != 0)) {
    UINT64 Fit;""", """  if (EFI_ERROR (Status)) {
    UINT64 LowStart, LowEnd, HighStart, HighEnd, Fit;
    if (X910FindSpan (Map, Size, Stride, &LowStart, &LowEnd, &HighStart, &HighEnd)) {
      Candidate = ALIGN_VALUE (LowStart, BLOCK_SIZE) + (Kernel->Base & (BLOCK_SIZE - 1));
      if ((Candidate >= LowStart) && (Candidate < LowEnd) && (LowEnd - Candidate >= SIZE_1GB) && (HighEnd > HighStart)) {
        Fit = (HighEnd - Candidate) & ~((UINT64)SIZE_256MB - 1);
        if (Fit > WindowSize) { Fit = WindowSize; }
        if ((Candidate + Fit > HighStart) && (Fit > BestBytes) && DarwinWindowSizeValid (Fit)) {
          EFI_PHYSICAL_ADDRESS Low = Candidate, High = HighStart;
          UINTN LowPages = EFI_SIZE_TO_PAGES (LowEnd - Candidate), HighPages = EFI_SIZE_TO_PAGES (Candidate + Fit - HighStart);
          Status = gBS->AllocatePages (AllocateAddress, EfiLoaderCode, LowPages, &Low);
          if (!EFI_ERROR (Status)) {
            Status = gBS->AllocatePages (AllocateAddress, EfiLoaderCode, HighPages, &High);
            if (EFI_ERROR (Status)) { gBS->FreePages (Low, LowPages); }
          }
          if (!EFI_ERROR (Status)) { *Address = Candidate; *WindowSizeInOut = Fit; }
        }
      }
    }
  }
  if (EFI_ERROR (Status) && (BestBytes != 0)) {
    UINT64 Fit;""")
replace("""STATIC
EFI_STATUS
AllocateWindow (KERNEL *Kernel, UINT64 *WindowSizeInOut, EFI_PHYSICAL_ADDRESS *Address)
{""", """// ram2: the pair of conventional runs (each extended over adjacent conventional descriptors by RunEnd) separated only by
// EfiReservedMemoryType descriptors (at most 1 GiB), the lower one at least 1 GiB, that spans the most memory.
STATIC
BOOLEAN
X910FindSpan (EFI_MEMORY_DESCRIPTOR *Map, UINTN Size, UINTN Stride, UINT64 *LowStart, UINT64 *LowEnd, UINT64 *HighStart, UINT64 *HighEnd)
{
  EFI_MEMORY_DESCRIPTOR *Descriptor;
  EFI_MEMORY_DESCRIPTOR *Next;
  UINTN                 Offset;
  UINTN                 Other;
  UINT64                End;
  UINT64                Gap;
  UINT64                High;
  BOOLEAN               Extended;
  BOOLEAN               Free;
  BOOLEAN               Found = FALSE;

  for (Offset = 0; Offset + Stride <= Size; Offset += Stride) {
    Descriptor = (EFI_MEMORY_DESCRIPTOR *)((UINT8 *)Map + Offset);
    if ((Descriptor->Type != EfiConventionalMemory) || (Descriptor->NumberOfPages == 0) ||
        (Descriptor->NumberOfPages >= (MAX_UINT64 - Descriptor->PhysicalStart) / EFI_PAGE_SIZE)) { continue; }
    End = RunEnd (Map, Size, Stride, Descriptor->PhysicalStart, Descriptor->PhysicalStart + EFI_PAGES_TO_SIZE (Descriptor->NumberOfPages));
    Gap = End;
    do {
      Extended = FALSE;
      Free = FALSE;
      for (Other = 0; Other + Stride <= Size; Other += Stride) {
        Next = (EFI_MEMORY_DESCRIPTOR *)((UINT8 *)Map + Other);
        if ((Next->PhysicalStart != Gap) || (Next->NumberOfPages == 0) ||
            (Next->NumberOfPages >= (MAX_UINT64 - Gap) / EFI_PAGE_SIZE)) { continue; }
        if (Next->Type == EfiReservedMemoryType) { Gap += EFI_PAGES_TO_SIZE (Next->NumberOfPages); Extended = TRUE; break; }
        if (Next->Type == EfiConventionalMemory) { Free = TRUE; }
      }
    } while (Extended && (Gap - End <= SIZE_1GB));
    if (!Free || (Gap == End) || (Gap - End > SIZE_1GB) || (End - Descriptor->PhysicalStart < SIZE_1GB)) { continue; }
    // RunEnd extends from Gap over the conventional descriptors that begin there.
    High = RunEnd (Map, Size, Stride, Gap, Gap);
    if ((High <= Gap) || (Found && (High - Descriptor->PhysicalStart <= *HighEnd - *LowStart))) { continue; }
    *LowStart = Descriptor->PhysicalStart;
    *LowEnd = End;
    *HighStart = Gap;
    *HighEnd = High;
    Found = TRUE;
  }
  return Found;
}

STATIC
EFI_STATUS
AllocateWindow (KERNEL *Kernel, UINT64 *WindowSizeInOut, EFI_PHYSICAL_ADDRESS *Address)
{""")
(out/'DarwinBoot.c').write_text(c)
digest = hashlib.sha256(c.encode()).hexdigest()
print('wrote', out/'DarwinBoot.c', digest)

repo = os.environ.get('X910_UEFI_REPO')
if repo:
    repo = Path(repo)
    package = repo/'DarwinBootArm64e'
    shutil.copytree(repo/'DarwinBootUfsDma', package, dirs_exist_ok=True)
    (package/'Driver/DarwinBoot.c').write_text(c)
    # quiet2: the hand-off code paints its stage marks black (same stores, same timing; nothing shows): the green "transition ran"
    # band, the cyan cache-clean progress and the orange/white/magenta/red stage squares. Each colour is a movz/movk pair whose
    # instructions are checked before they are changed.
    import re as _re
    hpath = package/'Driver/HandoffBlob.h'
    htext = hpath.read_text()
    head, rest = htext.split('{', 1)
    body, tail = rest.split('}', 1)
    blob = bytearray(int(x) for x in _re.findall(r'\d+', body))
    DARK = {0x30: (0x529FE00A, 0x72BFE00A), 0x88: (0x529FFFE7, 0x72BFE007), 0x11C: (0x5290000A, 0x72BFFFEA),
            0x17C: (0x529FFFEA, 0x72BFFFEA), 0x200: (0x52801FEA, 0x72BFFFEA), 0x24C: (0x5280000A, 0x72BFFFEA)}
    for at, (movz, movk) in DARK.items():
        got = (int.from_bytes(blob[at:at + 4], 'little'), int.from_bytes(blob[at + 4:at + 8], 'little'))
        if got != (movz, movk):
            raise SystemExit('hand-off colour at %#x is %08x %08x, expected %08x %08x' % (at, got[0], got[1], movz, movk))
        rd = movz & 0x1F
        blob[at:at + 4] = (0x52800000 | rd).to_bytes(4, 'little')                       # movz wN, #0
        blob[at + 4:at + 8] = (0x72A00000 | (0xFF00 << 5) | rd).to_bytes(4, 'little')    # movk wN, #0xff00, lsl #16 -> 0xFF000000
    hpath.write_text(head + '{\n' + ','.join(str(v) for v in blob) + '\n}' + tail)
    wpath = package/'Driver/WindowSize.h'
    wtext = wpath.read_text()
    if wtext.count('size <= 0x200000000ULL') != 1:
        raise SystemExit('WindowSize.h changed')
    wpath.write_text(wtext.replace('size <= 0x200000000ULL', 'size <= 0x400000000ULL'))
    inf = (package/'Driver/DarwinBoot.inf').read_text()
    if inf.count('B09F242C-CC9C-43A5-A3D8-D260A289A142') != 1 or inf.count('[Protocols]') != 1:
        raise SystemExit('UFS-DMA package INF changed')
    inf = inf.replace('BASE_NAME = DarwinBootUfsDma', 'BASE_NAME = DarwinBootArm64e').replace(
        'B09F242C-CC9C-43A5-A3D8-D260A289A142', 'B09F242C-CC9C-43A5-A3D8-D260A289A143')
    inf = inf.replace('[Protocols]', '[Protocols]\n  gEfiBlockIoProtocolGuid\n  gEfiPartitionInfoProtocolGuid')
    (package/'Driver/DarwinBoot.inf').write_text(inf)
    dsc = package/'DarwinBootUfsDma.dsc'
    (package/'DarwinBootArm64e.dsc').write_text(dsc.read_text().replace('DarwinBootUfsDma', 'DarwinBootArm64e'))
    dsc.unlink()
    builder = os.environ.get('X910_UEFI_BUILD', str(Path.home()/'x910-build/uefi/build-darwinboot.sh'))
    with (out/'build.log').open('w') as log:
        subprocess.run([builder, str(package)], stdout=log, stderr=subprocess.STDOUT, check=True)
    efi = next(repo.glob('Build/DarwinBootArm64e/DEBUG_CLANGPDB/AARCH64/DarwinBootArm64e.efi'))
    driver = out/'DarwinBootArm64e.efi'
    shutil.copyfile(efi, driver)
    manifest = dict(driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(), source_sha256=digest,
                    base='artifacts/darwinboot-ufs-dma (ef349c1e...)', parser='DarwinBoot 3c75734',
                    return_args=['x910-loader-misc=1', 'x910-loader-wdt=<60..600>'], addon_limit='512 MiB (apps2)',
                    window='largest run fallback, 6 GiB floor (ram1)', quiet='quiet2: no DEBUG/info lines, screen cleared before hand-off, hand-off marks black',
                    ram2='window over two conventional runs across reserved memory (<= 1 GiB gap), 16 GiB parser bound')
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))
