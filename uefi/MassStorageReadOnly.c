// SPDX-License-Identifier: BSD-2-Clause-Patent
// Separate diagnostic FV application; ordinary maintenance keeps its key gate.
#define X910_MSD_RO_AUTO 1
#define MassStorageEntry X910ReadOnlyMain
#include "MassStorage.c"
#undef MassStorageEntry

EFI_STATUS EFIAPI
MassStorageEntry (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_STATUS Status;
  Status = X910ReadOnlyMain (ImageHandle, SystemTable);
  if (mAssigned != 0) {
    // CoreStartImage automatically unloads an application on return, even
    // without an explicit UnloadImage call. Keep the proxy code/data alive.
    Print (L"USB cleanup incomplete: %r. Holding RO proxy memory; reboot to recovery.\r\n", Status);
    DEBUG ((DEBUG_ERROR, "X910 MSD: holding live RO proxies after cleanup error %r\n", Status));
    gBS->SetWatchdogTimer (0, 0, 0, NULL);
    for (;;) { gBS->Stall (1000000); }
  }
  return Status;
}
