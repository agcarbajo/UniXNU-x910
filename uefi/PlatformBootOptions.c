// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <Uefi.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PlatformBootOptionsLib.h>

STATIC EFI_GUID mUfsBoot = {0xbca70ba6, 0x14f4, 0x4b78, {0xa5,0xbc,0x68,0xdc,0x41,0x80,0x2a,0x26}};
STATIC EFI_GUID mUniXnu = {0x9b665204, 0xa133, 0x47a2, {0x93,0x96,0x9e,0x2b,0x37,0x0a,0x4e,0x25}};
STATIC EFI_GUID mMsd = {0xfb14ecd8, 0x9432, 0x48b8, {0xa6,0x92,0xae,0x4b,0xc1,0x9d,0x56,0x8b}};

VOID GetPlatformBootOptions (OUT EFI_PLATFORM_BOOT_OPTION **BootOption,
                             OUT UINT8 *BootOptionCount)
{
  EFI_PLATFORM_BOOT_OPTION *Options;
  *BootOption = NULL;
  *BootOptionCount = 0;
  Options = AllocateZeroPool (3 * sizeof (*Options));
  if (Options == NULL) { return; }
  Options[0].AppName = L"X910 UFS diagnostic and boot";
  Options[0].AppGuid = &mUfsBoot;
  Options[1].AppName = L"UniXNU boot manager";
  Options[1].AppGuid = &mUniXnu;
  Options[2].AppName = L"UFS maintenance - all LUNs (writable USB)";
  Options[2].AppGuid = &mMsd;
  // Visible menu actions; mass storage requires a deliberate user selection.
  *BootOption = Options;
  *BootOptionCount = 3;
}
