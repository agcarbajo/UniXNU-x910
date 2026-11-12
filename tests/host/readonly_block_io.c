#include <assert.h>
#include <stdio.h>
#include <string.h>
#undef NULL
#include "ReadOnlyBlockIo.h"

static EFI_BLOCK_IO_PROTOCOL Source;
static EFI_BLOCK_IO_MEDIA Media;
static unsigned Reads, Writes, Flushes, Resets;
static EFI_STATUS NextStatus;
static EFI_STATUS EFIAPI Read(EFI_BLOCK_IO_PROTOCOL *This, UINT32 Id, EFI_LBA Lba, UINTN Size, VOID *Buffer) {
  assert(This==&Source && Id==7 && Lba==0x123456789ULL && Size==4096);
  Reads++;memset(Buffer,0x5a,Size);
  Media.MediaId=8;Media.ReadOnly=FALSE;
  return NextStatus;
}
static EFI_STATUS EFIAPI Write(EFI_BLOCK_IO_PROTOCOL *This, UINT32 Id, EFI_LBA Lba, UINTN Size, VOID *Buffer) {
  (void)This;(void)Id;(void)Lba;(void)Size;(void)Buffer;Writes++;return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI Flush(EFI_BLOCK_IO_PROTOCOL *This) { (void)This;Flushes++;return EFI_SUCCESS; }
static EFI_STATUS EFIAPI Reset(EFI_BLOCK_IO_PROTOCOL *This, BOOLEAN Extended) {
  assert(This==&Source && Extended);Resets++;Media.LastBlock=900;Media.ReadOnly=FALSE;return NextStatus;
}
int main(void) {
  X910_READ_ONLY_BLOCK_IO Proxy;
  unsigned char Buffer[4096];
  memset(&Media,0,sizeof(Media));Media.MediaId=7;Media.BlockSize=4096;Media.LastBlock=999;Media.MediaPresent=TRUE;
  Source.Revision=EFI_BLOCK_IO_PROTOCOL_REVISION;Source.Media=&Media;
  Source.Reset=Reset;Source.ReadBlocks=Read;Source.WriteBlocks=Write;Source.FlushBlocks=Flush;
  assert(X910RoInitialize(NULL,&Source)==EFI_INVALID_PARAMETER);
  assert(X910RoInitialize(&Proxy,NULL)==EFI_INVALID_PARAMETER);
  Source.ReadBlocks=NULL;assert(X910RoInitialize(&Proxy,&Source)==EFI_INVALID_PARAMETER);Source.ReadBlocks=Read;
  assert(X910RoInitialize(&Proxy,&Source)==EFI_SUCCESS);
  assert(Proxy.Block.Media==&Proxy.Media && Proxy.Media.ReadOnly && !Media.ReadOnly);
  assert(Proxy.Media.LastBlock==999 && Proxy.Media.BlockSize==4096 && Proxy.Media.MediaId==7);
  for (unsigned i=0;i<8;i++) {
    assert(Proxy.Block.WriteBlocks(&Proxy.Block,i,i,0,NULL)==EFI_WRITE_PROTECTED);
    assert(Proxy.Block.WriteBlocks(&Proxy.Block,i,i,4096,Buffer)==EFI_WRITE_PROTECTED);
  }
  assert(Writes==0);
  NextStatus=EFI_SUCCESS;
  assert(Proxy.Block.ReadBlocks(&Proxy.Block,7,0x123456789ULL,sizeof(Buffer),Buffer)==EFI_SUCCESS);
  assert(Reads==1 && Buffer[0]==0x5a && Buffer[4095]==0x5a);
  assert(Proxy.Media.MediaId==8 && Proxy.Media.ReadOnly && !Media.ReadOnly);
  NextStatus=EFI_MEDIA_CHANGED;
  assert(Proxy.Block.ReadBlocks(&Proxy.Block,7,0x123456789ULL,sizeof(Buffer),Buffer)==EFI_MEDIA_CHANGED);
  NextStatus=EFI_DEVICE_ERROR;assert(Proxy.Block.Reset(&Proxy.Block,TRUE)==EFI_DEVICE_ERROR);
  assert(Resets==1 && Proxy.Media.LastBlock==900 && Proxy.Media.ReadOnly && !Media.ReadOnly);
  assert(Proxy.Block.WriteBlocks(&Proxy.Block,8,0,4096,Buffer)==EFI_WRITE_PROTECTED && Writes==0);
  assert(Proxy.Block.FlushBlocks(&Proxy.Block)==EFI_SUCCESS && Flushes==0);
  Source.Media=NULL;NextStatus=EFI_NO_MEDIA;
  assert(Proxy.Block.ReadBlocks(&Proxy.Block,7,0x123456789ULL,sizeof(Buffer),Buffer)==EFI_NO_MEDIA);
  assert(!Proxy.Media.MediaPresent && Proxy.Media.ReadOnly && Writes==0);
  puts("PASS: RO writes never forwarded; read/reset results and media changes preserved; source media unchanged; flush has no writes");
  return 0;
}
