// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <Uefi.h>
#include <Library/DebugLib.h>
#include <Library/IoLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Protocol/EFIClock.h>

EFI_STATUS EFIAPI NativeClockProbeEntry (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_CLOCK_PROTOCOL *Clock;
  EFI_STATUS Status;
  UINTN Index, Id;
  UINT32 Frequency;
  STATIC CONST CHAR8 *Names[] = {
    "gcc_ufs_phy_axi_clk", "gcc_ufs_phy_unipro_core_clk",
    "gcc_ufs_phy_ice_core_clk", "gcc_ufs_phy_phy_aux_clk"
  };
  (VOID)ImageHandle;
  (VOID)SystemTable;
  DEBUG ((DEBUG_ERROR, "X910 v6: reached probe after native ClockDxe, before ICBDxe\n"));
  Status = gBS->LocateProtocol (&gEfiClockProtocolGuid, NULL, (VOID **)&Clock);
  if (EFI_ERROR (Status)) {
    DEBUG ((DEBUG_ERROR, "X910 v6: native Clock protocol missing: %r\n", Status));
    return Status;
  }
  DEBUG ((DEBUG_ERROR, "X910 v6: native Clock protocol version=%lx\n", Clock->Version));
  for (Index = 0; Index < ARRAY_SIZE (Names); Index++) {
    DEBUG ((DEBUG_ERROR, "X910 v6: native Clock query %a\n", Names[Index]));
    Status = Clock->GetClockID (Clock, (CHAR8 *)Names[Index], &Id);
    if (!EFI_ERROR (Status)) {
      Frequency = 0;
      Status = Clock->GetClockFreqHz (Clock, Id, &Frequency);
      DEBUG ((DEBUG_ERROR, "X910 v6: %a frequency=%u status=%r\n", Names[Index], Frequency, Status));
    } else {
      DEBUG ((DEBUG_ERROR, "X910 v6: clock lookup failed: %r\n", Status));
    }
  }
  DEBUG ((DEBUG_ERROR, "X910 v6: after native Clock probe; next driver ICBDxe\n"));
  return EFI_SUCCESS;
}
