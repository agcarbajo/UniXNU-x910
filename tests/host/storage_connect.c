// Test the actual binding allowlist and discovery order without firmware I/O.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t EFI_STATUS;
typedef size_t UINTN;
typedef void VOID;
typedef void *EFI_HANDLE;
typedef int BOOLEAN;
typedef struct { uint32_t a;uint16_t b,c;uint8_t d[8]; } EFI_GUID;
typedef struct { uint8_t Type,SubType;uint16_t Length; } EFI_DEVICE_PATH_PROTOCOL;
typedef struct { EFI_DEVICE_PATH_PROTOCOL Header;EFI_GUID FvFileName; } MEDIA_FW_VOL_FILEPATH_DEVICE_PATH;
typedef struct { MEDIA_FW_VOL_FILEPATH_DEVICE_PATH File;EFI_DEVICE_PATH_PROTOCOL End; } PATH;
typedef struct { EFI_DEVICE_PATH_PROTOCOL *FilePath; } EFI_LOADED_IMAGE_PROTOCOL;
typedef struct { BOOLEAN LogicalPartition,MediaPresent; } MEDIA;
typedef struct { MEDIA *Media; } EFI_BLOCK_IO_PROTOCOL;
typedef struct BINDING EFI_DRIVER_BINDING_PROTOCOL;
struct BINDING {
 EFI_STATUS (*Supported)(EFI_DRIVER_BINDING_PROTOCOL *,EFI_HANDLE,EFI_DEVICE_PATH_PROTOCOL *);
 EFI_STATUS (*Start)(EFI_DRIVER_BINDING_PROTOCOL *,EFI_HANDLE,EFI_DEVICE_PATH_PROTOCOL *);
 EFI_HANDLE ImageHandle;
};
typedef struct {
 EFI_STATUS (*LocateHandleBuffer)(int,EFI_GUID *,VOID *,UINTN *,EFI_HANDLE **);
 EFI_STATUS (*HandleProtocol)(EFI_HANDLE,EFI_GUID *,VOID **);
} SERVICES;
#define STATIC static
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define E(x) (0x8000000000000000ULL|(x))
#define EFI_SUCCESS 0
#define EFI_NOT_FOUND E(1)
#define EFI_PROTOCOL_ERROR E(2)
#define EFI_UNSUPPORTED E(3)
#define EFI_ALREADY_STARTED E(4)
#define EFI_DEVICE_ERROR E(5)
#define EFI_ERROR(s) ((int64_t)(s)<0)
#define MEDIA_DEVICE_PATH 4
#define MEDIA_PIWG_FW_FILE_DP 6
#define ByProtocol 0
#define ZeroMem(p,n) memset(p,0,n)
#define FreePool free
#define DevicePathType(p) ((p)->Type)
#define DevicePathSubType(p) ((p)->SubType)
#define DevicePathNodeLength(p) ((p)->Length)
#define NextDevicePathNode(p) ((EFI_DEVICE_PATH_PROTOCOL *)((char *)(p)+(p)->Length))
#define IsDevicePathEnd(p) ((p)->Type==0x7f)
#define CompareGuid(a,b) (!memcmp(a,b,sizeof(EFI_GUID)))
#define DEBUG(x) do {} while(0)
#define Print(...) do {} while(0)
static EFI_GUID gEfiDriverBindingProtocolGuid,gEfiLoadedImageProtocolGuid,gEfiBlockIoProtocolGuid;
static SERVICES Services,*gBS=&Services;
static EFI_DRIVER_BINDING_PROTOCOL Bindings[4];
static EFI_LOADED_IMAGE_PROTOCOL Images[4];
static PATH ImagePaths[4];
typedef struct { EFI_DEVICE_PATH_PROTOCOL First,End;MEDIA Media;EFI_BLOCK_IO_PROTOCOL Block; } DISK;
static DISK Disks[7]; // two UFS disks, two children, SD, absent UFS, non-UFS
static unsigned Created,Done[3][7],Starts,Probes,Fail,Missing;
static int UfsLun(EFI_HANDLE h) {
 DISK *d=h;assert(d>=Disks && d<Disks+7);return d==Disks+4 || d==Disks+6?-1:(int)(d-Disks)%2;
}
static EFI_DEVICE_PATH_PROTOCOL *DevicePathFromHandle(EFI_HANDLE h) {return &((DISK *)h)->First;}
#include "../firmware/UfsStorageConnect.h"

static EFI_STATUS locate(int mode,EFI_GUID *g,VOID *search,UINTN *count,EFI_HANDLE **out) {
 assert(mode==0 && !search);EFI_HANDLE *a=malloc(8*sizeof(*a));*out=a;
 if(g==&gEfiDriverBindingProtocolGuid) {
  *count=Missing?3:4;for(unsigned i=0;i<*count;i++)a[i]=&Bindings[i];
 } else {
  assert(g==&gEfiBlockIoProtocolGuid);*count=0;
  for(unsigned i=0;i<7;i++)if((i!=2 && i!=3)||Created)a[(*count)++]=&Disks[i];
 }
 return 0;
}
static EFI_STATUS handle(EFI_HANDLE h,EFI_GUID *g,VOID **out) {
 if(g==&gEfiDriverBindingProtocolGuid) {*out=h;return 0;}
 if(g==&gEfiLoadedImageProtocolGuid) {*out=h;return 0;}
 assert(g==&gEfiBlockIoProtocolGuid);*out=&((DISK *)h)->Block;return 0;
}
static EFI_STATUS supported(EFI_DRIVER_BINDING_PROTOCOL *b,EFI_HANDLE h,EFI_DEVICE_PATH_PROTOCOL *path) {
 unsigned driver=b-Bindings,disk=(DISK *)h-Disks;
 assert(driver<3 && !path && UfsLun(h)>=0 && Disks[disk].Media.MediaPresent);
 Probes++;
 if(Done[driver][disk])return EFI_ALREADY_STARTED;
 if(driver==1)assert(!Disks[disk].Media.LogicalPartition && Done[0][disk]);
 if(driver==2 && disk<2)return EFI_UNSUPPORTED;
 if(driver==2)assert(Done[0][disk] && Created);
 return 0;
}
static EFI_STATUS start(EFI_DRIVER_BINDING_PROTOCOL *b,EFI_HANDLE h,EFI_DEVICE_PATH_PROTOCOL *path) {
 unsigned driver=b-Bindings,disk=(DISK *)h-Disks;assert(driver<3 && !path);Starts++;
 if(Fail && driver==1)return EFI_DEVICE_ERROR;
 Done[driver][disk]=1;if(driver==1)Created=1;return 0;
}
int main(void) {
 EFI_GUID guids[]={
  {0x6b38f7b4,0xad98,0x40e9,{0x90,0x93,0xac,0xa2,0xb5,0xa2,0x53,0xc4}},
  {0x1fa1f39e,0xfeff,0x4aae,{0xbd,0x7b,0x38,0xa0,0x70,0xa3,0xb6,0x09}},
  {0x961578fe,0xb6b7,0x44c3,{0xaf,0x35,0x6b,0xc7,0x05,0xcd,0x2b,0x1f}},
  {0x94f8a6a7,0xdc34,0x4101,{0x88,0xc1,0x99,0x17,0x9c,0xce,0xae,0x83}}
 };
 Services=(SERVICES){locate,handle};
 for(unsigned i=0;i<4;i++) {
  ImagePaths[i].File.Header=(EFI_DEVICE_PATH_PROTOCOL){4,6,sizeof(MEDIA_FW_VOL_FILEPATH_DEVICE_PATH)};
  ImagePaths[i].File.FvFileName=guids[i];ImagePaths[i].End.Type=0x7f;
  Images[i].FilePath=&ImagePaths[i].File.Header;Bindings[i]=(EFI_DRIVER_BINDING_PROTOCOL){supported,start,&Images[i]};
 }
 for(unsigned i=0;i<7;i++) {
  Disks[i].First.Length=sizeof(EFI_DEVICE_PATH_PROTOCOL);Disks[i].End.Type=(i==2||i==3)?4:0x7f;
  Disks[i].Media=(MEDIA){i==2||i==3,i!=5};Disks[i].Block.Media=&Disks[i].Media;
 }
 assert(X910ConnectUfsStorage()==0 && Created && Starts==8);
 assert(Done[2][2] && Done[2][3] && !Done[2][0] && !Done[2][1]);
 unsigned before=Starts;assert(X910ConnectUfsStorage()==0 && Starts==before);
 // A missing Fat binding causes no storage callback, and never probes USB.
 Bindings[2].ImageHandle=&Images[3];before=Probes;
 assert(X910ConnectUfsStorage()==EFI_NOT_FOUND && Probes==before);
 Bindings[2].ImageHandle=&Images[2];
 // Ambiguous duplicate image identity is rejected before touching disks.
 Bindings[3].ImageHandle=&Images[0];before=Probes;
 assert(X910ConnectUfsStorage()==EFI_PROTOCOL_ERROR && Probes==before);
 Bindings[3].ImageHandle=&Images[3];
 memset(Done,0,sizeof(Done));Created=0;Fail=1;
 assert(X910ConnectUfsStorage()==EFI_DEVICE_ERROR && !Created);
 puts("PASS: only three pinned storage bindings; UFS/media filters; partition dependency order; child re-enumeration; reentry; missing/ambiguous drivers; failure propagation; USB never probed");
 return 0;
}
