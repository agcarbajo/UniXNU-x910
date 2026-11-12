// SPDX-License-Identifier: BSD-2-Clause-Patent
// ConnectController is not a driver allowlist, even with DriverImageHandle.
// Call only these storage bindings, on UFS handles, in dependency order.
#include <Protocol/DriverBinding.h>

STATIC EFI_STATUS
X910ConnectUfsStorage (VOID)
{
  STATIC EFI_GUID Files[] = {
    {0x6b38f7b4,0xad98,0x40e9,{0x90,0x93,0xac,0xa2,0xb5,0xa2,0x53,0xc4}}, // DiskIoDxe
    {0x1fa1f39e,0xfeff,0x4aae,{0xbd,0x7b,0x38,0xa0,0x70,0xa3,0xb6,0x09}}, // PartitionDxe
    {0x961578fe,0xb6b7,0x44c3,{0xaf,0x35,0x6b,0xc7,0x05,0xcd,0x2b,0x1f}}  // Fat
  };
  STATIC UINTN Order[] = {0, 1, 0, 2};
  EFI_DRIVER_BINDING_PROTOCOL *Drivers[ARRAY_SIZE (Files)], *Binding;
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  EFI_BLOCK_IO_PROTOCOL *Block;
  EFI_DEVICE_PATH_PROTOCOL *Node;
  EFI_HANDLE *Handles;
  EFI_STATUS Status, Result;
  UINTN Count, Index, File, Pass, Driver;

  ZeroMem (Drivers, sizeof (Drivers));
  Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiDriverBindingProtocolGuid,
                                    NULL, &Count, &Handles);
  if (EFI_ERROR (Status)) { return Status; }
  for (Index = 0; Index < Count; Index++) {
    Status = gBS->HandleProtocol (Handles[Index], &gEfiDriverBindingProtocolGuid, (VOID **)&Binding);
    if (EFI_ERROR (Status) || Binding == NULL || Binding->Supported == NULL || Binding->Start == NULL) { continue; }
    Status = gBS->HandleProtocol (Binding->ImageHandle, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
    if (EFI_ERROR (Status) || Loaded == NULL) { continue; }
    for (Node = Loaded->FilePath; Node != NULL && !IsDevicePathEnd (Node); Node = NextDevicePathNode (Node)) {
      if (DevicePathType (Node) != MEDIA_DEVICE_PATH ||
          DevicePathSubType (Node) != MEDIA_PIWG_FW_FILE_DP ||
          DevicePathNodeLength (Node) != sizeof (MEDIA_FW_VOL_FILEPATH_DEVICE_PATH)) { continue; }
      for (File = 0; File < ARRAY_SIZE (Files); File++) {
        if (!CompareGuid (&((MEDIA_FW_VOL_FILEPATH_DEVICE_PATH *)Node)->FvFileName, &Files[File])) { continue; }
        if (Drivers[File] != NULL && Drivers[File] != Binding) {
          FreePool (Handles);
          return EFI_PROTOCOL_ERROR;
        }
        Drivers[File] = Binding;
      }
    }
  }
  FreePool (Handles);
  for (File = 0; File < ARRAY_SIZE (Files); File++) {
    if (Drivers[File] == NULL) {
      DEBUG ((DEBUG_ERROR, "X910 storage: missing binding %u\n", File));
      return EFI_NOT_FOUND;
    }
  }
  Result = EFI_SUCCESS;
  for (Pass = 0; Pass < ARRAY_SIZE (Order); Pass++) {
    Driver = Order[Pass];
    // Re-enumerate after PartitionDxe creates child Block I/O handles.
    Status = gBS->LocateHandleBuffer (ByProtocol, &gEfiBlockIoProtocolGuid,
                                      NULL, &Count, &Handles);
    if (EFI_ERROR (Status)) { return Status; }
    for (Index = 0; Index < Count; Index++) {
      if (UfsLun (Handles[Index]) < 0) { continue; }
      Status = gBS->HandleProtocol (Handles[Index], &gEfiBlockIoProtocolGuid, (VOID **)&Block);
      if (EFI_ERROR (Status) || Block == NULL || Block->Media == NULL || !Block->Media->MediaPresent) { continue; }
      if (Driver == 1 && Block->Media->LogicalPartition) { continue; }
      Node = DevicePathFromHandle (Handles[Index]);
      if (Driver == 1 && !IsDevicePathEnd (NextDevicePathNode (Node))) { continue; }
      Status = Drivers[Driver]->Supported (Drivers[Driver], Handles[Index], NULL);
      if (Status == EFI_ALREADY_STARTED || Status == EFI_UNSUPPORTED) { continue; }
      if (!EFI_ERROR (Status)) {
        Status = Drivers[Driver]->Start (Drivers[Driver], Handles[Index], NULL);
      }
      if (EFI_ERROR (Status) && Status != EFI_ALREADY_STARTED) {
        DEBUG ((DEBUG_ERROR, "X910 storage: driver=%u LU%d failed: %r\n", Driver, UfsLun (Handles[Index]), Status));
        Result = Status;
      }
    }
    FreePool (Handles);
  }
  return Result;
}
