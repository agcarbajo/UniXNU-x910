// Real shared UI-control header plus real serial sink functions, host fixtures.
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef void VOID;
typedef uintptr_t UINTN;
typedef uint64_t UINT64;
typedef uint32_t UINT32;
typedef uint8_t UINT8;
typedef int BOOLEAN;
typedef uint64_t EFI_STATUS;
typedef uintptr_t EFI_PHYSICAL_ADDRESS;
#define STATIC static
#define IN
#define OUT
#define CONST const
#define EFIAPI
#define TRUE 1
#define FALSE 0
#define EFI_ERROR(s) ((int64_t)(s)<0)
#define FRAME_BUFFER_SERIAL_LOG_SIGNATURE 0x474c4246U
#define FRAME_BUFFER_SERIAL_LOG_VERSION 1U
typedef struct {UINT32 Signature,Version;UINT64 WriteIndex;UINT32 Capacity,Reserved;UINT8 Data[];} FRAME_BUFFER_SERIAL_LOG;
static union {uint64_t align;UINT8 bytes[512];} Area;
static UINTN MockLogBase=(UINTN)&Area,MockLogSize=sizeof(Area);
#define FixedPcdGet64(token) MockLogBase
#define FixedPcdGet32(token) MockLogSize
#define ZeroMem(p,n) memset(p,0,n)
static VOID MemoryFence(VOID) {}
static VOID *WriteBackDataCacheRange(VOID *p,UINTN n) {(void)n;return p;}
static UINT8 Frame[64];
static unsigned Pixels,FrameFlushes,Lookups,IrqChanges;
static BOOLEAN Interrupts=TRUE;
static EFI_STATUS GetFrameBufferMemory(EFI_PHYSICAL_ADDRESS *base,UINT64 *length) {
 Lookups++;*base=(UINTN)Frame;*length=sizeof(Frame);return 0;
}
static BOOLEAN ArmGetInterruptState(VOID) {return Interrupts;}
static VOID ArmDisableInterrupts(VOID) {IrqChanges++;Interrupts=FALSE;}
static VOID ArmEnableInterrupts(VOID) {IrqChanges++;Interrupts=TRUE;}
static VOID WriteFrameBuffer(EFI_PHYSICAL_ADDRESS base,UINT64 length,UINT8 c) {
 assert(base==(UINTN)Frame && length==sizeof(Frame));Frame[Pixels++%sizeof(Frame)]=c;
}
static VOID *WriteBackInvalidateDataCacheRange(VOID *p,UINTN n) {
 assert(p==Frame && n==sizeof(Frame));FrameFlushes++;return p;
}
#include "../firmware/FrameBufferUiControl.h"
// INSERT_ACTUAL_SERIAL_FUNCTIONS
int main(void) {
 FRAME_BUFFER_SERIAL_LOG *log=(VOID *)&Area;
 UINT8 bytes[700];for(unsigned i=0;i<sizeof(bytes);i++)bytes[i]=(UINT8)i;
 assert(!X910FrameBufferUiOwned());
 assert(!X910SetFrameBufferUiOwner(TRUE) && X910FrameBufferUiOwned());
 assert(log->Capacity==sizeof(Area)-sizeof(*log) && log->Version==1);
 log->Reserved|=4; // preserve unrelated bits in the existing log header.
 assert(SerialPortWrite(bytes,sizeof(bytes))==sizeof(bytes));
 assert(!Pixels && !FrameFlushes && !Lookups && !IrqChanges && Interrupts);
 assert(log->WriteIndex==sizeof(bytes) && log->Reserved==5);
 for(unsigned i=sizeof(bytes)-log->Capacity;i<sizeof(bytes);i++)assert(log->Data[i%log->Capacity]==bytes[i]);
 assert(X910SetFrameBufferUiOwner(TRUE)); // nested menu keeps ownership.
 assert(X910SetFrameBufferUiOwner(FALSE) && !X910FrameBufferUiOwned());
 assert(log->Reserved==4);
 assert(SerialPortWrite(bytes,7)==7 && Pixels==7 && FrameFlushes==1 && Lookups==1 && IrqChanges==2 && Interrupts);
 assert(log->WriteIndex==707);
 assert(!X910SetFrameBufferUiOwner(TRUE));
 unsigned before=Pixels;UINT64 previous=log->WriteIndex;
 assert(SerialPortWrite(bytes,0)==0 && Pixels==before && log->WriteIndex==previous);
 assert(SerialPortWrite(bytes,13)==13 && Pixels==before && log->WriteIndex==previous+13);
 // A previously owned buffer is released at the start of a new BDS session.
 assert(X910SetFrameBufferUiOwner(FALSE));
 assert(!X910FrameBufferUiOwned());
 // Disabled logging uses the original rendering path and never touches RAM.
 UINT8 saved[sizeof(Area)];memcpy(saved,&Area,sizeof(saved));MockLogBase=0;
 assert(!X910SetFrameBufferUiOwner(TRUE) && !X910FrameBufferUiOwned());
 assert(SerialPortWrite(bytes,2)==2 && Pixels==before+2);
 assert(!memcmp(saved,&Area,sizeof(saved)));
 puts("PASS: UI ownership prevents framebuffer lookup/drawing/cache flush/IRQ changes; every log byte retained including wrap; rendering restored; nested ownership, zero-length writes, unrelated header bits and disabled log handled");
 return 0;
}
