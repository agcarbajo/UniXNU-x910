// SPDX-License-Identifier: BSD-2-Clause-Patent
// USB diagnostic proxy: reads/reset forward, writes never reach the UFS driver.
#ifndef X910_READ_ONLY_BLOCK_IO_H
#define X910_READ_ONLY_BLOCK_IO_H
#include <Uefi.h>
#include <Protocol/BlockIo.h>

typedef struct {
  EFI_BLOCK_IO_PROTOCOL Block;
  EFI_BLOCK_IO_MEDIA Media;
  EFI_BLOCK_IO_PROTOCOL *Source;
} X910_READ_ONLY_BLOCK_IO;

STATIC VOID X910RoRefresh (X910_READ_ONLY_BLOCK_IO *Proxy)
{
  if (Proxy->Source->Media != NULL) {
    Proxy->Media = *Proxy->Source->Media;
  } else {
    Proxy->Media.MediaPresent = FALSE;
  }
  Proxy->Media.ReadOnly = TRUE;
}

STATIC EFI_STATUS EFIAPI X910RoReset (EFI_BLOCK_IO_PROTOCOL *This, BOOLEAN Extended)
{
  X910_READ_ONLY_BLOCK_IO *Proxy = (X910_READ_ONLY_BLOCK_IO *)This;
  EFI_STATUS Status;
  if (Proxy->Source->Reset == NULL) { return EFI_UNSUPPORTED; }
  Status = Proxy->Source->Reset (Proxy->Source, Extended);
  X910RoRefresh (Proxy);
  return Status;
}

STATIC EFI_STATUS EFIAPI X910RoRead (EFI_BLOCK_IO_PROTOCOL *This, UINT32 MediaId,
                                    EFI_LBA Lba, UINTN Size, VOID *Buffer)
{
  X910_READ_ONLY_BLOCK_IO *Proxy = (X910_READ_ONLY_BLOCK_IO *)This;
  EFI_STATUS Status;
  Status = Proxy->Source->ReadBlocks (Proxy->Source, MediaId, Lba, Size, Buffer);
  X910RoRefresh (Proxy);
  return Status;
}

STATIC EFI_STATUS EFIAPI X910RoWrite (EFI_BLOCK_IO_PROTOCOL *This, UINT32 MediaId,
                                     EFI_LBA Lba, UINTN Size, VOID *Buffer)
{
  (VOID)This; (VOID)MediaId; (VOID)Lba; (VOID)Size; (VOID)Buffer;
  return EFI_WRITE_PROTECTED;
}

STATIC EFI_STATUS EFIAPI X910RoFlush (EFI_BLOCK_IO_PROTOCOL *This)
{
  // The proxy accepts no writes, so it has no pending data to flush.
  (VOID)This;
  return EFI_SUCCESS;
}

STATIC EFI_STATUS X910RoInitialize (X910_READ_ONLY_BLOCK_IO *Proxy,
                                   EFI_BLOCK_IO_PROTOCOL *Source)
{
  if ((Proxy == NULL) || (Source == NULL) || (Source->Media == NULL) ||
      (Source->ReadBlocks == NULL)) { return EFI_INVALID_PARAMETER; }
  Proxy->Source = Source;
  Proxy->Block = *Source;
  X910RoRefresh (Proxy);
  Proxy->Block.Media = &Proxy->Media;
  Proxy->Block.Reset = X910RoReset;
  Proxy->Block.ReadBlocks = X910RoRead;
  Proxy->Block.WriteBlocks = X910RoWrite;
  Proxy->Block.FlushBlocks = X910RoFlush;
  return EFI_SUCCESS;
}
#endif
