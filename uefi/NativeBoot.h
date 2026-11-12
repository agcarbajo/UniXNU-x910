// SPDX-License-Identifier: BSD-2-Clause-Patent
// Normal UI belongs to UniXNU; maintenance belongs to the existing UEFI UI.
#include "FrameBufferUiControl.h"
STATIC EFI_STATUS
X910StartNativeOption (EFI_BOOT_MANAGER_LOAD_OPTION *Option, CHAR16 *Mode)
{
  EFI_HANDLE Image;
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  EFI_STATUS Status;
  BOOLEAN PreviousOwner;
  Status = gBS->LoadImage (FALSE, gImageHandle, Option->FilePath, NULL, 0, &Image);
  if (EFI_ERROR (Status)) { return Status; }
  Status = gBS->HandleProtocol (Image, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
  if (EFI_ERROR (Status)) { gBS->UnloadImage (Image); return Status; }
  // In particular, don't pass unixnu:firmware (unconditional ConnectAll).
  Loaded->LoadOptions = Mode;
  Loaded->LoadOptionsSize = Mode == NULL ? 0 : (UINT32)StrSize (Mode);
  // Returning applications are automatically unloaded by CoreStartImage.
  PreviousOwner = X910SetFrameBufferUiOwner (Mode == NULL);
  Status = gBS->StartImage (Image, NULL, NULL);
  X910SetFrameBufferUiOwner (PreviousOwner);
  return Status;
}

STATIC EFI_STATUS
X910LaunchNativeFv (EFI_GUID *Guid, CHAR16 *Mode)
{
  EFI_BOOT_MANAGER_LOAD_OPTION *Options;
  EFI_DEVICE_PATH_PROTOCOL *Node;
  EFI_STATUS Status;
  UINTN Count, Index;
  BOOLEAN Found;
  Status = EFI_NOT_FOUND;
  Found = FALSE;
  Options = EfiBootManagerGetLoadOptions (&Count, LoadOptionTypeBoot);
  for (Index = 0; Index < Count && !Found; Index++) {
    for (Node = Options[Index].FilePath; Node != NULL && !IsDevicePathEnd (Node); Node = NextDevicePathNode (Node)) {
      if (DevicePathType (Node) == MEDIA_DEVICE_PATH &&
          DevicePathSubType (Node) == MEDIA_PIWG_FW_FILE_DP &&
          DevicePathNodeLength (Node) == sizeof (MEDIA_FW_VOL_FILEPATH_DEVICE_PATH) &&
          CompareGuid (&((MEDIA_FW_VOL_FILEPATH_DEVICE_PATH *)Node)->FvFileName, Guid)) {
        Found = TRUE;
        Status = X910StartNativeOption (&Options[Index], Mode);
        break;
      }
    }
  }
  EfiBootManagerFreeLoadOptions (Options, Count);
  return Status;
}

STATIC VOID
X910NativeBoot (BOOLEAN Maintenance)
{
  STATIC EFI_GUID Storage = {0xbca70ba6,0x14f4,0x4b78,{0xa5,0xbc,0x68,0xdc,0x41,0x80,0x2a,0x26}};
  STATIC EFI_GUID UniXnu = {0x9b665204,0xa133,0x47a2,{0x93,0x96,0x9e,0x2b,0x37,0x0a,0x4e,0x25}};
  STATIC CHAR16 DiscoverMode[] = L"X910-DISCOVER-ONLY";
  EFI_BOOT_MANAGER_LOAD_OPTION Menu;
  EFI_STATUS Status;

  gBS->SetWatchdogTimer (0, 0, 0, NULL);
  DEBUG ((DEBUG_ERROR, "X910 native boot: UFS discovery only\n"));
  Status = X910LaunchNativeFv (&Storage, DiscoverMode);
  DEBUG ((DEBUG_ERROR, "X910 native boot: discovery returned %r\n", Status));
  if (!Maintenance) {
    DEBUG ((DEBUG_ERROR, "X910 native boot: starting native UniXNU\n"));
    Status = X910LaunchNativeFv (&UniXnu, NULL);
    DEBUG ((DEBUG_ERROR, "X910 native boot: UniXNU returned %r\n", Status));
  }
  for (;;) {
    DEBUG ((DEBUG_ERROR, "X910 native boot: opening native UEFI menu\n"));
    Status = EfiBootManagerGetBootManagerMenu (&Menu);
    if (EFI_ERROR (Status)) { break; }
    Status = X910StartNativeOption (&Menu, NULL);
    EfiBootManagerFreeLoadOption (&Menu);
    if (EFI_ERROR (Status)) { break; }
    Status = X910LaunchNativeFv (&UniXnu, NULL);
    DEBUG ((DEBUG_ERROR, "X910 native boot: UniXNU returned %r\n", Status));
  }
  Print (L"Native boot manager failed: %r\r\n", Status);
  DEBUG ((DEBUG_ERROR, "X910 native boot: manager error %r\n", Status));
  for (;;) { gBS->Stall (1000000); }
}
