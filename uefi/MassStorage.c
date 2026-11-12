// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 maintenance: export whole UFS logical units, never GPT child handles.
#include <Uefi.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/DevicePathLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/EFIUsbMsd.h>
#include <Protocol/DevicePath.h>
#ifndef X910_MSD_RO_AUTO
#include "NativeMenuKeys.h"
#endif

#define UFS_LUN_COUNT 8
#define USB_BOT_LUN_COUNT 16
#ifdef X910_MSD_RO_AUTO
#include "ReadOnlyBlockIo.h"
STATIC X910_READ_ONLY_BLOCK_IO mReadOnly[UFS_LUN_COUNT];
#endif

STATIC EFI_USB_MSD_PROTOCOL *mMsd;
STATIC UINTN mAssigned;
STATIC EFI_GUID *mLunGuids[UFS_LUN_COUNT] = {
  &gEfiUfsLU0Guid, &gEfiUfsLU1Guid, &gEfiUfsLU2Guid, &gEfiUfsLU3Guid,
  &gEfiUfsLU4Guid, &gEfiUfsLU5Guid, &gEfiUfsLU6Guid, &gEfiUfsLU7Guid
};

STATIC EFI_STATUS
ClearAssignments (VOID)
{
  EFI_STATUS Status;
  // Clear only our slots, including a slot for which assignment returned error.
  while (mAssigned != 0) {
    Status = mMsd->AssignBlkIoHandle (mMsd, NULL, (UINT32)(mAssigned - 1));
    if (EFI_ERROR (Status)) {
      return Status;
    }
    mAssigned--;
  }
  return EFI_SUCCESS;
}

STATIC EFI_STATUS
AssignUfs (VOID)
{
  EFI_HANDLE *Handles;
  EFI_BLOCK_IO_PROTOCOL *BlockIo, *ExportIo;
  EFI_BLOCK_IO_PROTOCOL *Seen[UFS_LUN_COUNT];
  EFI_DEVICE_PATH_PROTOCOL *Path;
  EFI_STATUS Status;
  UINTN Count, Index, Lun, Previous;
  UINT8 Capacity;
  BOOLEAN Found;

  Status = mMsd->QueryMaxLun (mMsd, &Capacity);
  // The pinned QRD8550 binary returns a count of 16, not a last index.
  // Do not guess if a different binary fails the query.
  if (EFI_ERROR (Status) || (Capacity == 0) || (Capacity > USB_BOT_LUN_COUNT)) {
    return EFI_ERROR (Status) ? Status : EFI_UNSUPPORTED;
  }
#ifdef X910_MSD_RO_AUTO
  Print (L"USB slots: %u; read-only whole UFS units only.\r\n", Capacity);
#else
  Print (L"USB slots: %u; writable whole UFS units only.\r\n", Capacity);
#endif
  Handles = NULL;
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid,
                                    NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) {
    return Status;
  }
  ZeroMem (Seen, sizeof (Seen));
  for (Lun = 0; Lun < UFS_LUN_COUNT; Lun++) {
    Found = FALSE;
    for (Index = 0; Index < Count; Index++) {
      Status = gBS->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid,
                                    (VOID **)&BlockIo);
      if (EFI_ERROR (Status) || (BlockIo->Media == NULL) ||
          BlockIo->Media->LogicalPartition || !BlockIo->Media->MediaPresent) {
        continue;
      }
      Path = DevicePathFromHandle (Handles[Index]);
      if ((Path == NULL) || (DevicePathType (Path) != HARDWARE_DEVICE_PATH) ||
          (DevicePathSubType (Path) != HW_VENDOR_DP) ||
          (DevicePathNodeLength (Path) != sizeof (VENDOR_DEVICE_PATH)) ||
          !IsDevicePathEnd (NextDevicePathNode (Path)) ||
          !CompareGuid (&((VENDOR_DEVICE_PATH *)Path)->Guid, mLunGuids[Lun])) {
        continue;
      }
      for (Previous = 0; Previous < mAssigned; Previous++) {
        if (Seen[Previous] == BlockIo) {
          break;
        }
      }
      if (Previous != mAssigned) {
        continue;
      }
      if (mAssigned >= Capacity) {
        Print (L"Not enough USB slots for all discovered UFS units.\r\n");
        FreePool (Handles);
        return EFI_OUT_OF_RESOURCES;
      }
      ExportIo = BlockIo;
#ifdef X910_MSD_RO_AUTO
      Status = X910RoInitialize (&mReadOnly[mAssigned], BlockIo);
      if (EFI_ERROR (Status)) { FreePool (Handles); return Status; }
      ExportIo = &mReadOnly[mAssigned].Block;
#endif
      Status = mMsd->AssignBlkIoHandle (mMsd, ExportIo, (UINT32)mAssigned);
      if (EFI_ERROR (Status)) {
        // Include this slot in cleanup; assignment may have changed state.
        mAssigned++;
        FreePool (Handles);
        return Status;
      }
      Seen[mAssigned] = BlockIo;
      Print (L"UFS LU%u -> USB LUN%u: block=%u blocks=%Lu read-only=%u\r\n",
             Lun, mAssigned, BlockIo->Media->BlockSize,
             BlockIo->Media->LastBlock + 1, ExportIo->Media->ReadOnly);
      DEBUG ((DEBUG_ERROR, "X910 MSD: UFS LU%u -> USB LUN%u, block=%u last=%Lx\n",
              Lun, mAssigned, BlockIo->Media->BlockSize, BlockIo->Media->LastBlock));
      mAssigned++;
      Found = TRUE;
      break;
    }
    if (!Found) {
      Print (L"UFS LU%u: not present\r\n", Lun);
    }
  }
  FreePool (Handles);
  return (mAssigned == 0) ? EFI_NOT_FOUND : EFI_SUCCESS;
}

EFI_STATUS EFIAPI
MassStorageEntry (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_STATUS Status, StopStatus, CleanupStatus;
  EFI_INPUT_KEY Key;
#ifndef X910_MSD_RO_AUTO
  UINTN EventIndex;
#endif
  (VOID)ImageHandle;
  (VOID)SystemTable;

#ifdef X910_MSD_RO_AUTO
  Print (L"\r\nX910 UFS USB READ-ONLY PROBE\r\n");
  Print (L"All host writes are blocked by Block I/O proxies.\r\n");
#else
  Print (L"\r\nX910 UFS maintenance - all discovered UFS LUNs\r\n");
#endif
  Status = gBS->LocateProtocol (&gEfiUsbMsdProtocolGuid, NULL, (VOID **)&mMsd);
  if (EFI_ERROR (Status)) {
    Print (L"USB device-mode protocol unavailable: %r\r\n", Status);
    return Status;
  }
#ifndef X910_MSD_RO_AUTO
  if ((gST->ConIn == NULL) || (gST->ConIn->WaitForKey == NULL)) {
    return EFI_UNSUPPORTED;
  }
#endif
  // A prior failed StopDevice kept its assignments alive. Do not overwrite
  // those slots or index the eight-element Seen array past its end on reentry.
  if (mAssigned != 0) {
    Status = mMsd->StopDevice (mMsd);
    if (EFI_ERROR (Status) && (Status != EFI_NOT_READY)) { return Status; }
    Status = ClearAssignments ();
    if (EFI_ERROR (Status)) { return Status; }
  }
  Status = AssignUfs ();
  if (EFI_ERROR (Status)) {
    Print (L"Cannot export UFS: %r. Check UFSDxe diagnostics.\r\n", Status);
    CleanupStatus = ClearAssignments ();
    return EFI_ERROR (CleanupStatus) ? CleanupStatus : Status;
  }
#ifndef X910_MSD_RO_AUTO
  Print (L"\r\nHost writes are enabled for GPT maintenance.\r\n");
  Print (L"Power/Enter: start USB. Volume Up/Esc: return.\r\n");
  for (;;) {
    Status = gBS->WaitForEvent (1, &gST->ConIn->WaitForKey, &EventIndex);
    if (EFI_ERROR (Status)) { break; }
    Status = gST->ConIn->ReadKeyStroke (gST->ConIn, &Key);
    if (EFI_ERROR (Status)) { continue; }
    X910NormalizeConfirmKey (&Key);
    if ((Key.ScanCode == SCAN_UP) || (Key.ScanCode == SCAN_ESC)) {
      return ClearAssignments ();
    }
    if (Key.UnicodeChar == CHAR_CARRIAGE_RETURN) { break; }
  }
  if (EFI_ERROR (Status)) {
    CleanupStatus = ClearAssignments ();
    return EFI_ERROR (CleanupStatus) ? CleanupStatus : Status;
  }
#else
  Print (L"Starting read-only USB device automatically...\r\n");
#endif
  gBS->SetWatchdogTimer (0, 0, 0, NULL);
  DEBUG ((DEBUG_ERROR, "X910 MSD: StartDevice begin\n"));
  Status = mMsd->StartDevice (mMsd);
  DEBUG ((DEBUG_ERROR, "X910 MSD: StartDevice returned %r\n", Status));
  if (!EFI_ERROR (Status)) {
    Print (L"USB active. Eject host disks before Volume Up/Esc to stop.\r\n");
    for (;;) {
      Status = mMsd->EventHandler (mMsd);
      if (EFI_ERROR (Status) && (Status != EFI_NOT_READY)) { break; }
      // ReadKeyStroke leaves Key undefined when there is no input.
      if ((gST->ConIn != NULL) && (gST->ConIn->ReadKeyStroke != NULL) &&
          !EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key)) &&
          ((Key.ScanCode == SCAN_UP) || (Key.ScanCode == SCAN_ESC))) {
        Status = EFI_SUCCESS;
        break;
      }
      gBS->Stall (100);
    }
  }
  // StartDevice may have partially started the controller on an error path.
  StopStatus = mMsd->StopDevice (mMsd);
  if (EFI_ERROR (StopStatus) && (StopStatus != EFI_NOT_READY)) {
    Print (L"USB stop failed: %r. Keep storage handles assigned.\r\n", StopStatus);
    return StopStatus;
  }
  CleanupStatus = ClearAssignments ();
  return EFI_ERROR (CleanupStatus) ? CleanupStatus : Status;
}
