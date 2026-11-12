"""Run the real assignment/lifecycle C code against a small UEFI host mock."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOCK = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
typedef uint64_t EFI_STATUS;
typedef size_t UINTN;
typedef uint32_t UINT32;
typedef uint8_t UINT8;
typedef int BOOLEAN;
typedef void VOID;
typedef struct { int value; } EFI_GUID;
typedef struct { UINT8 Type, SubType; uint16_t Length; } EFI_DEVICE_PATH_PROTOCOL;
typedef struct { EFI_DEVICE_PATH_PROTOCOL Header; EFI_GUID Guid; } VENDOR_DEVICE_PATH;
typedef struct { VENDOR_DEVICE_PATH Vendor; EFI_DEVICE_PATH_PROTOCOL End; } PATH;
typedef struct { int LogicalPartition, MediaPresent, ReadOnly; UINT32 BlockSize; uint64_t LastBlock; } MEDIA;
typedef struct { MEDIA *Media; } EFI_BLOCK_IO_PROTOCOL;
typedef struct HANDLE { EFI_BLOCK_IO_PROTOCOL Block; MEDIA Media; PATH Path; } HANDLE;
typedef HANDLE *EFI_HANDLE;
typedef struct { unsigned ScanCode; wchar_t UnicodeChar; } EFI_INPUT_KEY;
typedef struct INPUT { void *WaitForKey; EFI_STATUS (*ReadKeyStroke)(struct INPUT *, EFI_INPUT_KEY *); } INPUT;
typedef struct { INPUT *ConIn; } EFI_SYSTEM_TABLE;
typedef struct _EFI_USB_MSD_PROTOCOL EFI_USB_MSD_PROTOCOL;
struct _EFI_USB_MSD_PROTOCOL {
  EFI_STATUS (*AssignBlkIoHandle)(EFI_USB_MSD_PROTOCOL *, EFI_BLOCK_IO_PROTOCOL *, UINT32);
  EFI_STATUS (*QueryMaxLun)(EFI_USB_MSD_PROTOCOL *, UINT8 *);
  EFI_STATUS (*EventHandler)(EFI_USB_MSD_PROTOCOL *);
  EFI_STATUS (*StartDevice)(EFI_USB_MSD_PROTOCOL *);
  EFI_STATUS (*StopDevice)(EFI_USB_MSD_PROTOCOL *);
};
typedef struct {
  EFI_STATUS (*LocateHandleBuffer)(int, EFI_GUID *, void *, UINTN *, EFI_HANDLE **);
  EFI_STATUS (*HandleProtocol)(EFI_HANDLE, EFI_GUID *, void **);
  EFI_STATUS (*LocateProtocol)(EFI_GUID *, void *, void **);
  EFI_STATUS (*WaitForEvent)(UINTN, void **, UINTN *);
  EFI_STATUS (*SetWatchdogTimer)(UINTN, UINTN, UINTN, void *);
  void (*Stall)(UINTN);
} SERVICES;
#define STATIC static
#define IN
#define OUT
#define EFIAPI
#define TRUE 1
#define FALSE 0
#define EFI_SUCCESS 0
#define E(x) (0x8000000000000000ULL | (x))
#define EFI_NOT_FOUND E(1)
#define EFI_UNSUPPORTED E(2)
#define EFI_OUT_OF_RESOURCES E(3)
#define EFI_DEVICE_ERROR E(4)
#define EFI_NOT_READY E(5)
#define EFI_ERROR(s) ((int64_t)(s) < 0)
#define ByProtocol 0
#define HARDWARE_DEVICE_PATH 1
#define HW_VENDOR_DP 4
#define SCAN_UP 1
#define SCAN_ESC 23
#define SCAN_RIGHT 3
#define SCAN_NULL 0
#define CHAR_CARRIAGE_RETURN 13
#define DEBUG_ERROR 1
#define DEBUG(x) do {} while(0)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define Print(...) do {} while(0)
#define ZeroMem(p,n) memset(p,0,n)
#define FreePool(p) free(p)
#define CompareGuid(a,b) ((a)->value == (b)->value)
#define DevicePathType(p) ((p)->Type)
#define DevicePathSubType(p) ((p)->SubType)
#define DevicePathNodeLength(p) ((p)->Length)
#define NextDevicePathNode(p) ((EFI_DEVICE_PATH_PROTOCOL *)((char *)(p)+(p)->Length))
#define IsDevicePathEnd(p) ((p)->Type == 0x7f)
#define DevicePathFromHandle(h) (&(h)->Path.Vendor.Header)
EFI_GUID gEfiUfsLU0Guid={0},gEfiUfsLU1Guid={1},gEfiUfsLU2Guid={2},gEfiUfsLU3Guid={3};
EFI_GUID gEfiUfsLU4Guid={4},gEfiUfsLU5Guid={5},gEfiUfsLU6Guid={6},gEfiUfsLU7Guid={7};
EFI_GUID gEfiBlockIoProtocolGuid={10},gEfiUsbMsdProtocolGuid={11};
static SERVICES Services, *gBS=&Services;
static EFI_SYSTEM_TABLE SystemTable, *gST=&SystemTable;
static HANDLE Disk[16];
static size_t DiskCount;
static UINT8 Capacity;
static int FailQuery, FailSlot, FailStop, Starts, Assigns, Clears;
static EFI_BLOCK_IO_PROTOCOL *Slots[16];
static EFI_STATUS assign(EFI_USB_MSD_PROTOCOL *t, EFI_BLOCK_IO_PROTOCOL *b, UINT32 slot) {
  (void)t; assert(slot<16);
  if(!b) { Slots[slot]=NULL; Clears++; return 0; }
  if((int)slot==FailSlot) return EFI_DEVICE_ERROR;
  assert(!Slots[slot]); Slots[slot]=b; Assigns++; return 0;
}
static EFI_STATUS query(EFI_USB_MSD_PROTOCOL *t,UINT8 *c) { (void)t; *c=Capacity; return FailQuery?EFI_DEVICE_ERROR:0; }
static EFI_STATUS events(EFI_USB_MSD_PROTOCOL *t) { (void)t; return EFI_NOT_READY; }
static EFI_STATUS start(EFI_USB_MSD_PROTOCOL *t) { (void)t; Starts++; return 0; }
static EFI_STATUS stop(EFI_USB_MSD_PROTOCOL *t) { (void)t; return FailStop?EFI_DEVICE_ERROR:0; }
static EFI_USB_MSD_PROTOCOL Protocol={assign,query,events,start,stop};
static EFI_STATUS locate(int kind, EFI_GUID *g,void *k, UINTN *n,EFI_HANDLE **h) {
  (void)kind;(void)g;(void)k; *n=DiskCount; *h=malloc(DiskCount*sizeof(**h));
  for(size_t i=0;i<DiskCount;i++) (*h)[i]=&Disk[i]; return 0;
}
static EFI_STATUS handle(EFI_HANDLE h,EFI_GUID *g,void **b) { (void)g; *b=&h->Block; return 0; }
static EFI_STATUS protocol(EFI_GUID *g,void *k,void **p) { (void)g;(void)k; *p=&Protocol; return 0; }
static EFI_STATUS key(INPUT *t,EFI_INPUT_KEY *k) { (void)t; k->ScanCode=SCAN_UP; k->UnicodeChar=0; return 0; }
static EFI_STATUS waitkey(UINTN n,void **e,UINTN *i) { (void)n;(void)e;*i=0;return 0; }
static EFI_STATUS watchdog(UINTN a,UINTN b,UINTN c,void *d) { (void)a;(void)b;(void)c;(void)d;return 0; }
static void stall(UINTN t) { (void)t; }
'''
CASES = r'''
static void reset(unsigned mask, unsigned capacity) {
  assert(mAssigned==0); memset(Disk,0,sizeof(Disk)); memset(Slots,0,sizeof(Slots));
  DiskCount=0; Capacity=capacity; FailQuery=0; FailSlot=-1; FailStop=0; Starts=0; Assigns=0; Clears=0;
  for(unsigned lun=0;lun<8;lun++) if(mask & (1u<<lun)) {
    HANDLE *d=&Disk[DiskCount++]; d->Block.Media=&d->Media;
    d->Media.MediaPresent=1; d->Media.BlockSize=4096; d->Media.LastBlock=100+lun;
    d->Path.Vendor.Header=(EFI_DEVICE_PATH_PROTOCOL){1,4,sizeof(VENDOR_DEVICE_PATH)};
    d->Path.Vendor.Guid.value=lun; d->Path.End.Type=0x7f;
  }
  mMsd=&Protocol;
}
int main(void) {
  INPUT input={(void *)1,key}; SystemTable.ConIn=&input;
  Services=(SERVICES){locate,handle,protocol,waitkey,watchdog,stall};
  // Real six-LUN tablet: LU6 and LU7 are absent, so no phantom USB disks.
  reset(0x3f,16); assert(AssignUfs()==0); assert(mAssigned==6 && Assigns==6);
  assert(Slots[5]==&Disk[5].Block && !Slots[6]); assert(ClearAssignments()==0);
  // Sparse numbering must remain dense in USB slots without losing physical identity.
  reset(0xa5,16); assert(AssignUfs()==0); assert(mAssigned==4);
  for(unsigned i=0;i<4;i++) assert(Slots[i]==&Disk[i].Block); assert(ClearAssignments()==0);
  // Exact capacity is legal: regression for old Assigned+1==Capacity break.
  reset(0xff,8); assert(AssignUfs()==0 && mAssigned==8); assert(ClearAssignments()==0);
  reset(0xff,6); assert(AssignUfs()==EFI_OUT_OF_RESOURCES); assert(ClearAssignments()==0);
  // No media, GPT child, or foreign storage must become a whole-disk export.
  reset(0x3f,16); Disk[0].Media.MediaPresent=0; Disk[1].Media.LogicalPartition=1;
  Disk[2].Path.Vendor.Guid.value=99; assert(AssignUfs()==0 && mAssigned==3); assert(ClearAssignments()==0);
  reset(0,16); assert(AssignUfs()==EFI_NOT_FOUND && mAssigned==0);
  reset(1,16); FailQuery=1; assert(AssignUfs()==EFI_DEVICE_ERROR && mAssigned==0);
  reset(1,0); assert(AssignUfs()==EFI_UNSUPPORTED && mAssigned==0);
  reset(1,17); assert(AssignUfs()==EFI_UNSUPPORTED && mAssigned==0);
  // Error cleanup and cancellation perform no USB start.
  reset(0x3f,16); FailSlot=3; assert(MassStorageEntry(NULL,gST)==EFI_DEVICE_ERROR);
  assert(mAssigned==0 && Starts==0 && Clears==4);
  reset(0x3f,16); assert(MassStorageEntry(NULL,gST)==0); assert(mAssigned==0 && Starts==0);
  // Failed stop on a prior invocation cannot overwrite live slot associations.
  reset(0x3f,16); assert(AssignUfs()==0); FailStop=1;
  assert(MassStorageEntry(NULL,gST)==EFI_DEVICE_ERROR && mAssigned==6 && Assigns==6);
  FailStop=0; assert(MassStorageEntry(NULL,gST)==0 && mAssigned==0 && Starts==0);
  puts("PASS: six LUNs, sparse LUNs, eight slots, capacity, filters, errors, cancellation, reentry");
  return 0;
}
'''

class MassStorageTests(unittest.TestCase):
    def test_actual_c_with_uefi_mock(self):
        source = re.sub(r'^#include[^\n]*\n', '', (ROOT / 'firmware/MassStorage.c').read_text(), flags=re.M)
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp) / 'mass.c'
            exe = Path(tmp) / 'mass'
            keys = (ROOT/'firmware/NativeMenuKeys.h').read_text()
            c.write_text(MOCK + keys + source + CASES)
            subprocess.run(['cc', '-std=c11', '-g', '-fsanitize=address,undefined', '-o', str(exe), str(c)], check=True)
            subprocess.run([str(exe)], check=True)

if __name__ == '__main__':
    unittest.main()
