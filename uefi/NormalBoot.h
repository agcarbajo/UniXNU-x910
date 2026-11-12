// SPDX-License-Identifier: BSD-2-Clause-Patent
// Board BDS policy: normal UFS boot first; maintenance only after user input.
STATIC EFI_GUID mX910Apps[] = {
  {0xbca70ba6,0x14f4,0x4b78,{0xa5,0xbc,0x68,0xdc,0x41,0x80,0x2a,0x26}},
  {0x9b665204,0xa133,0x47a2,{0x93,0x96,0x9e,0x2b,0x37,0x0a,0x4e,0x25}},
  {0x31ca2bd5,0x5ec4,0x46a3,{0xaa,0xd4,0xaa,0x21,0xa4,0x45,0xe4,0xf8}},
  {0xfb14ecd8,0x9432,0x48b8,{0xa6,0x92,0xae,0x4b,0xc1,0x9d,0x56,0x8b}}
};

STATIC EFI_STATUS
X910Launch (UINTN App, BOOLEAN Report)
{
  EFI_BOOT_MANAGER_LOAD_OPTION *Options;
  EFI_DEVICE_PATH_PROTOCOL *Node;
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  EFI_STATUS Status;
  EFI_HANDLE AppImage;
  UINTN Count, Index;
  STATIC CHAR16 NormalMode[] = L"X910-NORMAL-BOOT";
  STATIC CHAR16 ReportMode[] = L"X910-REPORT-ONLY";

  if (App >= ARRAY_SIZE (mX910Apps)) { return EFI_INVALID_PARAMETER; }
  AppImage = NULL;
  {
    Status = EFI_NOT_FOUND;
    Options = EfiBootManagerGetLoadOptions (&Count, LoadOptionTypeBoot);
    for (Index = 0; Index < Count; Index++) {
      for (Node = Options[Index].FilePath; Node != NULL && !IsDevicePathEnd (Node);
           Node = NextDevicePathNode (Node)) {
        if ((DevicePathType (Node) == MEDIA_DEVICE_PATH) &&
            (DevicePathSubType (Node) == MEDIA_PIWG_FW_FILE_DP) &&
            (DevicePathNodeLength (Node) == sizeof (MEDIA_FW_VOL_FILEPATH_DEVICE_PATH)) &&
            CompareGuid (&((MEDIA_FW_VOL_FILEPATH_DEVICE_PATH *)Node)->FvFileName, &mX910Apps[App])) {
          Status = gBS->LoadImage (FALSE, gImageHandle, Options[Index].FilePath,
                                  NULL, 0, &AppImage);
          break;
        }
      }
      if (AppImage != NULL || (EFI_ERROR (Status) && Status != EFI_NOT_FOUND)) { break; }
    }
    EfiBootManagerFreeLoadOptions (Options, Count);
    if (EFI_ERROR (Status)) { return Status; }
  }
  Status = gBS->HandleProtocol (AppImage, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
  if (EFI_ERROR (Status)) { gBS->UnloadImage (AppImage); return Status; }
  // No unixnu:firmware marker: avoid its unconditional ConnectAll sweep.
  Loaded->LoadOptions = Report ? ReportMode : NormalMode;
  Loaded->LoadOptionsSize = Report ? sizeof (ReportMode) : sizeof (NormalMode);
  DEBUG ((DEBUG_ERROR, "X910 normal boot: launch app=%u report=%u\n", App, Report));
  Status = gBS->StartImage (AppImage, NULL, NULL);
  DEBUG ((DEBUG_ERROR, "X910 normal boot: app=%u returned %r\n", App, Status));
  // CoreStartImage unloads returning applications itself. The RO wrapper must
  // remain running whenever backend references to its proxies survive cleanup.
  return Status;
}

STATIC VOID
X910NormalBoot (VOID)
{
  EFI_STATUS Status;
  EFI_INPUT_KEY Key;
  UINTN Selected, Index;
  BOOLEAN Draw;
  STATIC CHAR16 *Names[] = {
    L"Boot UniXNU from UFS", L"Open UniXNU manager (firmware)",
    L"Mass Storage: all present UFS LUNs (read-only)",
    L"Mass Storage: all present UFS LUNs (writable maintenance)",
    L"UFS diagnostic report"
  };

  gBS->SetWatchdogTimer (0, 0, 0, NULL);
  DEBUG ((DEBUG_ERROR, "X910 normal boot: automatic UFS loader\n"));
  Status = X910Launch (0, FALSE);
  Print (L"\r\nUFS boot returned: %r\r\n", Status);
  Print (L"An X910 kernel, ADT and iPadOS filesystem are required to boot iPadOS.\r\n");
  DEBUG ((DEBUG_ERROR, "X910 normal boot: manual menu; no automatic Mass Storage\n"));
  Selected = 0;
  Draw = TRUE;
  for (;;) {
    if (Draw) {
      Print (L"\r\nX910 boot / maintenance\r\n");
      for (Index = 0; Index < ARRAY_SIZE (Names); Index++) {
        Print (L"%s%u. %s\r\n", Index == Selected ? L"> " : L"  ", Index + 1, Names[Index]);
      }
      Print (L"Volume/arrow keys: select; Power/Enter: run. Digits 1-5: select.\r\n");
      if (gST->ConIn == NULL || gST->ConIn->ReadKeyStroke == NULL) {
        Print (L"Console input unavailable; holding here.\r\n");
        DEBUG ((DEBUG_ERROR, "X910 normal boot: ConIn unavailable\n"));
      }
      Draw = FALSE;
    }
    if (gST->ConIn != NULL && gST->ConIn->ReadKeyStroke != NULL &&
        !EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
      if (Key.ScanCode == SCAN_DOWN) { Selected = (Selected + 1) % ARRAY_SIZE (Names); Draw = TRUE; }
      else if (Key.ScanCode == SCAN_UP) { Selected = (Selected + ARRAY_SIZE (Names) - 1) % ARRAY_SIZE (Names); Draw = TRUE; }
      else if (Key.UnicodeChar >= L'1' && Key.UnicodeChar <= L'5') { Selected = Key.UnicodeChar - L'1'; Draw = TRUE; }
      else if (Key.UnicodeChar == CHAR_CARRIAGE_RETURN) {
        Status = X910Launch (Selected == 4 ? 0 : Selected, Selected == 4);
        Print (L"Selected application returned: %r\r\n", Status);
        Draw = TRUE;
      }
    }
    gBS->Stall (10000);
  }
}
