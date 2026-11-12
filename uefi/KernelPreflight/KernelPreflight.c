// SPDX-License-Identifier: BSD-2-Clause-Patent
// Observe the actual UEFI handoff environment before constructing an XNU ADT.
// This application is not XNU. It changes no MMIO, CPU power or boot variables.
#include <Uefi.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/LoadedImage.h>
#include <Protocol/SimpleFileSystem.h>
#include <Library/BaseMemoryLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PrintLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>

#define REPORT_BYTES 32768
#define WINDOW_BYTES 0x20000000ULL
#define ALIGNMENT 0x200000ULL
STATIC CHAR8 Report[REPORT_BYTES];
STATIC UINTN Used;
STATIC BOOLEAN Overflow;

STATIC VOID Field (CONST CHAR8 *Name, UINT64 Value)
{
  UINTN Count;
  if (REPORT_BYTES - Used < 160) { Overflow = TRUE; return; }
  Count = AsciiSPrint (Report + Used, REPORT_BYTES - Used, "%a=0x%lx\n", Name, Value);
  Used += Count;
}

STATIC UINT64 RunEnd (UINT8 *Map, UINTN Size, UINTN Stride, UINT64 End)
{
  UINTN Offset;
  BOOLEAN Extended;
  EFI_MEMORY_DESCRIPTOR *Descriptor;
  do {
    Extended = FALSE;
    for (Offset = 0; Offset + Stride <= Size; Offset += Stride) {
      Descriptor = (EFI_MEMORY_DESCRIPTOR *)(Map + Offset);
      if (Descriptor->Type == EfiConventionalMemory &&
          Descriptor->PhysicalStart == End && Descriptor->NumberOfPages != 0 &&
          Descriptor->NumberOfPages <= (MAX_UINT64 - End) / EFI_PAGE_SIZE) {
        End += EFI_PAGES_TO_SIZE (Descriptor->NumberOfPages);
        Extended = TRUE;
      }
    }
  } while (Extended);
  return End;
}

STATIC EFI_STATUS SaveReport (EFI_HANDLE Image)
{
  EFI_LOADED_IMAGE_PROTOCOL *Loaded;
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs;
  EFI_FILE_PROTOCOL *Root, *Directory, *File;
  EFI_STATUS Status, CloseStatus;
  UINTN Size;
  Status = gBS->HandleProtocol (Image, &gEfiLoadedImageProtocolGuid, (VOID **)&Loaded);
  if (EFI_ERROR (Status)) { return Status; }
  Status = gBS->HandleProtocol (Loaded->DeviceHandle, &gEfiSimpleFileSystemProtocolGuid, (VOID **)&Fs);
  if (EFI_ERROR (Status)) { return Status; }
  Status = Fs->OpenVolume (Fs, &Root);
  if (EFI_ERROR (Status)) { return Status; }
  Status = Root->Open (Root, &Directory, L"\\EFI\\UniXNU\\X910",
                       EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE | EFI_FILE_MODE_CREATE,
                       EFI_FILE_DIRECTORY);
  if (EFI_ERROR (Status)) { Root->Close (Root); return Status; }
  // Use a fresh report and refuse to overwrite it. This avoids requiring
  // SetInfo/truncation support from the firmware filesystem implementation.
  Status = Directory->Open (Directory, &File, L"kernel-preflight-v2.txt", EFI_FILE_MODE_READ, 0);
  if (!EFI_ERROR (Status)) {
    File->Close (File);
    Directory->Close (Directory);
    Root->Close (Root);
    return EFI_ALREADY_STARTED;
  }
  if (Status != EFI_NOT_FOUND) {
    Directory->Close (Directory);
    Root->Close (Root);
    return Status;
  }
  Status = Directory->Open (Directory, &File, L"kernel-preflight-v2.txt",
                            EFI_FILE_MODE_READ | EFI_FILE_MODE_WRITE | EFI_FILE_MODE_CREATE, 0);
  if (!EFI_ERROR (Status)) {
    Size = Used;
    Status = File->Write (File, &Size, Report);
    Print (L"X910 report write: %r, %u / %u bytes\r\n", Status, (UINT32)Size, (UINT32)Used);
    if (!EFI_ERROR (Status) && Size != Used) { Status = EFI_DEVICE_ERROR; }
    if (!EFI_ERROR (Status)) {
      Status = File->Flush (File);
      Print (L"X910 report flush: %r\r\n", Status);
    }
    CloseStatus = File->Close (File);
    if (!EFI_ERROR (Status)) { Status = CloseStatus; }
  }
  Directory->Close (Directory);
  Root->Close (Root);
  return Status;
}

EFI_STATUS EFIAPI UefiMain (EFI_HANDLE Image, EFI_SYSTEM_TABLE *SystemTable)
{
  UINT64 El, Midr, Mpidr, Frequency, Mmfr0, Candidate, End, BestBytes, BestStart;
  UINT8 *Map;
  UINTN Size, Capacity, Key, Stride, Offset, Index, Attempt;
  UINT32 Version;
  EFI_MEMORY_DESCRIPTOR *Descriptor;
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
  EFI_PHYSICAL_ADDRESS Allocation;
  EFI_STATUS Status, AllocationStatus, FreeStatus;
  (VOID)SystemTable;
  Used = 0;
  Overflow = FALSE;
  __asm__ volatile ("mrs %0, CurrentEL" : "=r" (El));
  __asm__ volatile ("mrs %0, MIDR_EL1" : "=r" (Midr));
  __asm__ volatile ("mrs %0, MPIDR_EL1" : "=r" (Mpidr));
  __asm__ volatile ("mrs %0, CNTFRQ_EL0" : "=r" (Frequency));
  __asm__ volatile ("mrs %0, ID_AA64MMFR0_EL1" : "=r" (Mmfr0));
  Field ("format_version", 1);
  Field ("current_el", El >> 2);
  Field ("midr_el1", Midr);
  Field ("mpidr_el1", Mpidr);
  Field ("cntfrq_hz", Frequency);
  Field ("id_aa64mmfr0_el1", Mmfr0);
  Field ("requested_window_bytes", WINDOW_BYTES);
  Status = gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop);
  Field ("gop_status", Status);
  if (!EFI_ERROR (Status) && Gop->Mode != NULL && Gop->Mode->Info != NULL) {
    Field ("gop_framebuffer_base", Gop->Mode->FrameBufferBase);
    Field ("gop_framebuffer_bytes", Gop->Mode->FrameBufferSize);
    Field ("gop_width", Gop->Mode->Info->HorizontalResolution);
    Field ("gop_height", Gop->Mode->Info->VerticalResolution);
    Field ("gop_pixels_per_scanline", Gop->Mode->Info->PixelsPerScanLine);
    Field ("gop_pixel_format", Gop->Mode->Info->PixelFormat);
    Field ("gop_red_mask", Gop->Mode->Info->PixelInformation.RedMask);
    Field ("gop_green_mask", Gop->Mode->Info->PixelInformation.GreenMask);
    Field ("gop_blue_mask", Gop->Mode->Info->PixelInformation.BlueMask);
  }
  Map = NULL;
  Capacity = 0;
  Stride = 0;
  Status = EFI_BUFFER_TOO_SMALL;
  for (Attempt = 0; Attempt < 4; Attempt++) {
    Size = Capacity;
    Status = gBS->GetMemoryMap (&Size, (EFI_MEMORY_DESCRIPTOR *)Map, &Key, &Stride, &Version);
    if (Status != EFI_BUFFER_TOO_SMALL) { break; }
    if (Map != NULL) { FreePool (Map); Map = NULL; }
    if (Size > MAX_UINTN - 64 * sizeof (EFI_MEMORY_DESCRIPTOR)) { Status = EFI_OUT_OF_RESOURCES; break; }
    Capacity = Size + 64 * sizeof (EFI_MEMORY_DESCRIPTOR);
    Map = AllocatePool (Capacity);
    if (Map == NULL) { Status = EFI_OUT_OF_RESOURCES; break; }
  }
  Field ("memory_map_status", Status);
  BestBytes = 0;
  BestStart = 0;
  Allocation = 0;
  AllocationStatus = EFI_OUT_OF_RESOURCES;
  FreeStatus = EFI_NOT_STARTED;
  if (!EFI_ERROR (Status) && Stride >= sizeof (EFI_MEMORY_DESCRIPTOR) && Size % Stride == 0) {
    Field ("memory_map_stride", Stride);
    Field ("memory_map_count", Size / Stride);
    for (Offset = 0, Index = 0; Offset + Stride <= Size; Offset += Stride, Index++) {
      CHAR8 Name[64];
      Descriptor = (EFI_MEMORY_DESCRIPTOR *)(Map + Offset);
      AsciiSPrint (Name, sizeof (Name), "memory_%u_type", (UINT32)Index); Field (Name, Descriptor->Type);
      AsciiSPrint (Name, sizeof (Name), "memory_%u_base", (UINT32)Index); Field (Name, Descriptor->PhysicalStart);
      AsciiSPrint (Name, sizeof (Name), "memory_%u_pages", (UINT32)Index); Field (Name, Descriptor->NumberOfPages);
      AsciiSPrint (Name, sizeof (Name), "memory_%u_attributes", (UINT32)Index); Field (Name, Descriptor->Attribute);
      if (Descriptor->Type != EfiConventionalMemory || Descriptor->NumberOfPages == 0 ||
          Descriptor->NumberOfPages > (MAX_UINT64 - Descriptor->PhysicalStart) / EFI_PAGE_SIZE) { continue; }
      End = RunEnd (Map, Size, Stride, Descriptor->PhysicalStart + EFI_PAGES_TO_SIZE (Descriptor->NumberOfPages));
      if (End - Descriptor->PhysicalStart > BestBytes) { BestBytes = End - Descriptor->PhysicalStart; BestStart = Descriptor->PhysicalStart; }
      Candidate = ALIGN_VALUE (Descriptor->PhysicalStart, ALIGNMENT);
      if (Allocation == 0 && Candidate >= Descriptor->PhysicalStart && End >= Candidate && End - Candidate >= WINDOW_BYTES) {
        Allocation = Candidate;
      }
    }
    if (Allocation != 0) {
      AllocationStatus = gBS->AllocatePages (AllocateAddress, EfiLoaderData, EFI_SIZE_TO_PAGES (WINDOW_BYTES), &Allocation);
      if (!EFI_ERROR (AllocationStatus)) {
        FreeStatus = gBS->FreePages (Allocation, EFI_SIZE_TO_PAGES (WINDOW_BYTES));
      }
    }
  } else if (!EFI_ERROR (Status)) { Status = EFI_COMPROMISED_DATA; }
  Field ("largest_free_run_base", BestStart);
  Field ("largest_free_run_bytes", BestBytes);
  Field ("window_base", Allocation);
  Field ("window_allocate_status", AllocationStatus);
  Field ("window_free_status", FreeStatus);
  if (Map != NULL) { FreePool (Map); }
  if (Overflow) { return EFI_BAD_BUFFER_SIZE; }
  Status = SaveReport (Image);
  Print (L"X910 XNU preflight: report %r; CPU EL%u, timer %lu Hz\r\n", Status, (UINT32)(El >> 2), Frequency);
  Print (L"Window allocation: %r; release: %r. Returning to UniXNU in 8 seconds.\r\n", AllocationStatus, FreeStatus);
  gBS->Stall (8000000);
  return Status;
}
