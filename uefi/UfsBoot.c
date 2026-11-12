// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <Uefi.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/DevicePathLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/BlockIo.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/SimpleFileSystem.h>

STATIC EFI_GUID *mUfsGuids[] = {
  &gEfiUfsLU0Guid, &gEfiUfsLU1Guid, &gEfiUfsLU2Guid, &gEfiUfsLU3Guid,
  &gEfiUfsLU4Guid, &gEfiUfsLU5Guid, &gEfiUfsLU6Guid, &gEfiUfsLU7Guid
};

STATIC VOID ReportCpuFeatures (VOID)
{
  UINT64 CurrentEl, Mmfr0, Mmfr2, Isar1, CounterFrequency;
  __asm__ volatile ("mrs %0, CurrentEL" : "=r" (CurrentEl));
  __asm__ volatile ("mrs %0, ID_AA64MMFR0_EL1" : "=r" (Mmfr0));
  __asm__ volatile ("mrs %0, ID_AA64MMFR2_EL1" : "=r" (Mmfr2));
  __asm__ volatile ("mrs %0, ID_AA64ISAR1_EL1" : "=r" (Isar1));
  __asm__ volatile ("mrs %0, CNTFRQ_EL0" : "=r" (CounterFrequency));
  Print (L"CPU: EL%Lu CNTFRQ=%Lu MMFR0=%016Lx MMFR2=%016Lx ISAR1=%016Lx\r\n",
         CurrentEl >> 2, CounterFrequency, Mmfr0, Mmfr2, Isar1);
  Print (L"CPU fields (raw): TGran4=%Lx TGran16=%Lx NV=%Lx\r\n",
         (Mmfr0 >> 28) & 0xf, (Mmfr0 >> 20) & 0xf, (Mmfr2 >> 24) & 0xf);
  DEBUG ((DEBUG_ERROR, "X910 CPU: EL%Lu CNTFRQ=%Lu MMFR0=%016Lx MMFR2=%016Lx ISAR1=%016Lx\n",
          CurrentEl >> 2, CounterFrequency, Mmfr0, Mmfr2, Isar1));
}

STATIC INTN UfsLun (EFI_HANDLE Handle)
{
  EFI_DEVICE_PATH_PROTOCOL *Path;
  UINTN Lun;
  Path = DevicePathFromHandle (Handle);
  if ((Path == NULL) || (DevicePathType (Path) != HARDWARE_DEVICE_PATH) ||
      (DevicePathSubType (Path) != HW_VENDOR_DP) ||
      (DevicePathNodeLength (Path) != sizeof (VENDOR_DEVICE_PATH))) { return -1; }
  for (Lun = 0; Lun < ARRAY_SIZE (mUfsGuids); Lun++) {
    if (CompareGuid (&((VENDOR_DEVICE_PATH *)Path)->Guid, mUfsGuids[Lun])) {
      return (INTN)Lun;
    }
  }
  return -1;
}

#include "UfsStorageConnect.h"

EFI_STATUS EFIAPI UefiMain (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_HANDLE *Handles, Child;
  EFI_BLOCK_IO_PROTOCOL *BlockIo;
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs;
  EFI_FILE_PROTOCOL *Root, *File;
  EFI_DEVICE_PATH_PROTOCOL *Path;
  EFI_STATUS Status, LastStatus;
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  BOOLEAN ReportOnly, DiscoverOnly;
  UINT32 Crc;
  STATIC CONST CHAR16 ReportMode[] = L"X910-REPORT-ONLY";
  STATIC CONST CHAR16 DiscoverMode[] = L"X910-DISCOVER-ONLY";
  UINTN Count, Index;
  VOID *Buffer;
  INTN Lun;
  CHAR16 *Names[] = { L"\\EFI\\UniXNU\\UniXNU.efi", L"\\EFI\\BOOT\\BOOTAA64.EFI" };
  UINTN Name, RawCount;
  (VOID)SystemTable;

  ReportOnly = FALSE;
  DiscoverOnly = FALSE;
  Status = gBS->HandleProtocol (ImageHandle, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
  if (!EFI_ERROR (Status) && (Loaded->LoadOptions != NULL) &&
      (Loaded->LoadOptionsSize == sizeof (ReportMode)) &&
      (CompareMem (Loaded->LoadOptions, ReportMode, sizeof (ReportMode)) == 0)) {
    ReportOnly = TRUE;
  }
  if (!EFI_ERROR (Status) && Loaded->LoadOptions != NULL &&
      Loaded->LoadOptionsSize == sizeof (DiscoverMode) &&
      CompareMem (Loaded->LoadOptions, DiscoverMode, sizeof (DiscoverMode)) == 0) {
    DiscoverOnly = TRUE;
  }

  Print (L"\r\nX910: boot from UFS\r\n");
  DEBUG ((DEBUG_ERROR, "X910 boot: normal UFS path, report-only=%u\n", ReportOnly));
  if (ReportOnly) { ReportCpuFeatures (); }
  if (!ReportOnly) {
    Status = X910ConnectUfsStorage ();
    Print (L"UFS storage discovery: %r\r\n", Status);
    DEBUG ((DEBUG_ERROR, "X910 boot: storage-only bindings returned %r\n", Status));
    if (DiscoverOnly) { return Status; }
    goto DiscoverFilesystems;
  }
  RawCount = 0;
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid,
                                    NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) { return Status; }
  for (Index = 0; Index < Count; Index++) {
    Lun = UfsLun (Handles[Index]);
    if (Lun < 0) { continue; }
    Status = gBS->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid, (VOID **)&BlockIo);
    if (EFI_ERROR (Status) || (BlockIo->Media == NULL) ||
        BlockIo->Media->LogicalPartition || !BlockIo->Media->MediaPresent) { continue; }
    RawCount++;
    Print (L"LU%d block=%u last=%Lx ro=%u\r\n", Lun, BlockIo->Media->BlockSize,
           BlockIo->Media->LastBlock, BlockIo->Media->ReadOnly);
    if ((BlockIo->Media->BlockSize < 512) || (BlockIo->Media->BlockSize > SIZE_64KB) ||
        (BlockIo->Media->LastBlock < 1)) { continue; }
    Buffer = AllocateAlignedPages (EFI_SIZE_TO_PAGES (BlockIo->Media->BlockSize),
                                   BlockIo->Media->IoAlign > EFI_PAGE_SIZE ? BlockIo->Media->IoAlign : EFI_PAGE_SIZE);
    if (Buffer == NULL) { continue; }
    Status = BlockIo->ReadBlocks (BlockIo, BlockIo->Media->MediaId, 1,
                                  BlockIo->Media->BlockSize, Buffer);
    Crc = 0;
    if (!EFI_ERROR (Status)) { gBS->CalculateCrc32 (Buffer, BlockIo->Media->BlockSize, &Crc); }
    Print (L"  Primary GPT read: %r signature=%a CRC32=%08x\r\n", Status,
           (!EFI_ERROR (Status) && (CompareMem (Buffer, "EFI PART", 8) == 0)) ? "EFI PART" : "absent", Crc);
    Status = BlockIo->ReadBlocks (BlockIo, BlockIo->Media->MediaId, BlockIo->Media->LastBlock,
                                  BlockIo->Media->BlockSize, Buffer);
    Crc = 0;
    if (!EFI_ERROR (Status)) { gBS->CalculateCrc32 (Buffer, BlockIo->Media->BlockSize, &Crc); }
    Print (L"  Backup GPT read: %r signature=%a CRC32=%08x\r\n", Status,
           (!EFI_ERROR (Status) && (CompareMem (Buffer, "EFI PART", 8) == 0)) ? "EFI PART" : "absent", Crc);
    FreeAlignedPages (Buffer, EFI_SIZE_TO_PAGES (BlockIo->Media->BlockSize));
  }
  FreePool (Handles);
  if (ReportOnly) {
    Print (L"\r\nWhole UFS LUNs reported: %u\r\n", RawCount);
    Print (L"\r\nX910 UFS REPORT COMPLETE - report-only mode\r\n");
    Print (L"No EFI image started. Keeping this report on screen.\r\n");
    gBS->SetWatchdogTimer (0, 0, 0, NULL);
    for (;;) { gBS->Stall (1000000); }
  }
DiscoverFilesystems:
  // Only UFS filesystems qualify. An SD fallback must not mask a failed UFS test.
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiSimpleFileSystemProtocolGuid,
                                    NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) {
    Print (L"No readable UFS filesystem: %r\r\n", Status);
    DEBUG ((DEBUG_ERROR, "X910 boot: no filesystem handles: %r\n", Status));
    return Status;
  }
  LastStatus = EFI_NOT_FOUND;
  for (Index = 0; Index < Count; Index++) {
    Lun = UfsLun (Handles[Index]);
    if (Lun < 0) { continue; }
    Status = gBS->HandleProtocol (Handles[Index], &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs);
    if (EFI_ERROR (Status)) { continue; }
    Root = NULL;
    Status = Fs->OpenVolume (Fs, &Root);
    if (EFI_ERROR (Status)) { continue; }
    for (Name = 0; Name < ARRAY_SIZE (Names); Name++) {
      File = NULL;
      Status = Root->Open (Root, &File, Names[Name], EFI_FILE_MODE_READ, 0);
      if (EFI_ERROR (Status)) { continue; }
      File->Close (File);
      Path = FileDevicePath (Handles[Index], Names[Name]);
      if (Path == NULL) { LastStatus = EFI_OUT_OF_RESOURCES; break; }
      Print (L"Loading UFS LU%d %s\r\n", Lun, Names[Name]);
      DEBUG ((DEBUG_ERROR, "X910 boot: loading UFS LU%d %s\n", Lun, Names[Name]));
      Status = gBS->LoadImage (FALSE, ImageHandle, Path, NULL, 0, &Child);
      FreePool (Path);
      if (!EFI_ERROR (Status)) {
        Status = gBS->StartImage (Child, NULL, NULL);
        // CoreStartImage automatically unloads an application that returns.
      }
      LastStatus = Status;
      Print (L"EFI image returned: %r\r\n", Status);
    }
    Root->Close (Root);
  }
  FreePool (Handles);
  Print (L"UFS boot result: %r\r\n", LastStatus);
  DEBUG ((DEBUG_ERROR, "X910 boot: UFS loader returned %r\n", LastStatus));
  return LastStatus;
}
