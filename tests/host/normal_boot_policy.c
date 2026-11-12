// Execute the board's real BDS policy against a deterministic host mock.
#include <assert.h>
#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
typedef uint64_t EFI_STATUS;
typedef size_t UINTN;
typedef int BOOLEAN;
typedef uint16_t CHAR16;
typedef void VOID;
typedef void *EFI_HANDLE;
typedef struct { uint32_t a;uint16_t b,c;uint8_t d[8]; } EFI_GUID;
typedef struct { uint8_t Type,SubType;uint16_t Length; } EFI_DEVICE_PATH_PROTOCOL;
typedef struct { EFI_DEVICE_PATH_PROTOCOL Header;EFI_GUID FvFileName; } MEDIA_FW_VOL_FILEPATH_DEVICE_PATH;
typedef struct { MEDIA_FW_VOL_FILEPATH_DEVICE_PATH File;EFI_DEVICE_PATH_PROTOCOL End; } PATH;
typedef struct { EFI_DEVICE_PATH_PROTOCOL *FilePath; } EFI_BOOT_MANAGER_LOAD_OPTION;
typedef struct { VOID *LoadOptions;UINTN LoadOptionsSize; } EFI_LOADED_IMAGE_PROTOCOL;
typedef struct { unsigned ScanCode;CHAR16 UnicodeChar; } EFI_INPUT_KEY;
typedef struct INPUT { EFI_STATUS (*ReadKeyStroke)(struct INPUT *,EFI_INPUT_KEY *); } INPUT;
typedef struct { INPUT *ConIn; } SYSTEM;
typedef struct {
 EFI_STATUS (*LoadImage)(BOOLEAN,EFI_HANDLE,EFI_DEVICE_PATH_PROTOCOL *,VOID *,UINTN,EFI_HANDLE *);
 EFI_STATUS (*HandleProtocol)(EFI_HANDLE,EFI_GUID *,VOID **);
 EFI_STATUS (*StartImage)(EFI_HANDLE,VOID *,VOID *);
 EFI_STATUS (*UnloadImage)(EFI_HANDLE);
 EFI_STATUS (*SetWatchdogTimer)(UINTN,UINTN,UINTN,VOID *);
 VOID (*Stall)(UINTN);
} SERVICES;
#define STATIC static
#define EFI_SUCCESS 0
#define E(x) (0x8000000000000000ULL|(x))
#define EFI_NOT_FOUND E(1)
#define EFI_INVALID_PARAMETER E(2)
#define EFI_ERROR(s) ((int64_t)(s)<0)
#define TRUE 1
#define FALSE 0
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define MEDIA_DEVICE_PATH 4
#define MEDIA_PIWG_FW_FILE_DP 6
#define SCAN_DOWN 2
#define SCAN_UP 1
#define CHAR_CARRIAGE_RETURN 13
#define DevicePathType(p) ((p)->Type)
#define DevicePathSubType(p) ((p)->SubType)
#define DevicePathNodeLength(p) ((p)->Length)
#define NextDevicePathNode(p) ((EFI_DEVICE_PATH_PROTOCOL *)((char *)(p)+(p)->Length))
#define IsDevicePathEnd(p) ((p)->Type==0x7f)
#define CompareGuid(a,b) (!memcmp(a,b,sizeof(EFI_GUID)))
#define Print(...) mock_print(__VA_ARGS__)
#define DEBUG(x) do {} while(0)
#define LoadOptionTypeBoot 0
static EFI_GUID gEfiLoadedImageProtocolGuid;
static EFI_HANDLE gImageHandle;
static SERVICES Services,*gBS=&Services;
static SYSTEM System,*gST=&System;
static EFI_BOOT_MANAGER_LOAD_OPTION *EfiBootManagerGetLoadOptions(UINTN *,int);
static VOID EfiBootManagerFreeLoadOptions(EFI_BOOT_MANAGER_LOAD_OPTION *,UINTN);
static VOID mock_print(const CHAR16 *fmt,...) {(void)fmt;}
#include "../firmware/NormalBoot.h"

static PATH Paths[4];
static EFI_BOOT_MANAGER_LOAD_OPTION Options[4];
static EFI_LOADED_IMAGE_PROTOCOL Loaded;
static unsigned Loads,Starts,Apps[8],Reports[8],Stalls,KeyIndex,KeyCount;
static EFI_INPUT_KEY Keys[4];
static jmp_buf End;
static BOOLEAN Missing;
static EFI_BOOT_MANAGER_LOAD_OPTION *EfiBootManagerGetLoadOptions(UINTN *count,int type) {
 assert(type==0);*count=Missing?0:4;return Options;
}
static VOID EfiBootManagerFreeLoadOptions(EFI_BOOT_MANAGER_LOAD_OPTION *o,UINTN count) {
 assert(o==Options && count==(Missing?0:4));
}
static EFI_STATUS load(BOOLEAN policy,EFI_HANDLE parent,EFI_DEVICE_PATH_PROTOCOL *path,VOID *buf,UINTN size,EFI_HANDLE *out) {
 assert(!policy && parent==gImageHandle && !buf && !size);
 for(unsigned i=0;i<4;i++) if(path==Options[i].FilePath) {*out=(VOID *)(uintptr_t)(i+1);Loads++;return 0;}
 abort();
}
static EFI_STATUS handle(EFI_HANDLE h,EFI_GUID *g,VOID **out) {
 assert((uintptr_t)h>=1 && (uintptr_t)h<=4 && g==&gEfiLoadedImageProtocolGuid);*out=&Loaded;return 0;
}
static EFI_STATUS start(EFI_HANDLE h,VOID *a,VOID *b) {
 assert(!a && !b && Starts<8 && Loaded.LoadOptions);
 Apps[Starts]=(unsigned)(uintptr_t)h-1;
 Reports[Starts]=!memcmp(Loaded.LoadOptions,L"X910-REPORT-ONLY",sizeof(L"X910-REPORT-ONLY"));
 assert(Loaded.LoadOptionsSize==sizeof(L"X910-NORMAL-BOOT") || Reports[Starts]);
 Starts++;return EFI_NOT_FOUND;
}
static EFI_STATUS unload(EFI_HANDLE h) {(void)h;abort();}
static EFI_STATUS watchdog(UINTN a,UINTN b,UINTN c,VOID *d) {assert(!a&&!b&&!c&&!d);return 0;}
static VOID stall(UINTN us) {assert(us==10000);if(++Stalls==10)longjmp(End,1);}
static EFI_STATUS key(INPUT *in,EFI_INPUT_KEY *out) {
 assert(in==System.ConIn);if(KeyIndex==KeyCount)return EFI_NOT_FOUND;*out=Keys[KeyIndex++];return 0;
}
static VOID run(int selected,BOOLEAN enter,BOOLEAN input) {
 INPUT in={key};System.ConIn=input?&in:NULL;Loads=Starts=Stalls=KeyIndex=KeyCount=0;
 if(selected>=0)Keys[KeyCount++]=(EFI_INPUT_KEY){0,(CHAR16)('1'+selected)};
 if(enter)Keys[KeyCount++]=(EFI_INPUT_KEY){0,13};
 if(!setjmp(End))X910NormalBoot();
 assert(Loads==Starts && Starts>=1 && Apps[0]==0 && !Reports[0]);
 if(!enter || !input)assert(Starts==1);
 else {assert(Starts==2 && Apps[1]==(unsigned)(selected==4?0:selected));assert(Reports[1]==(selected==4));}
}
int main(void) {
 Services=(SERVICES){load,handle,start,unload,watchdog,stall};
 for(unsigned i=0;i<4;i++) {
  Paths[i].File.Header=(EFI_DEVICE_PATH_PROTOCOL){4,6,sizeof(MEDIA_FW_VOL_FILEPATH_DEVICE_PATH)};
  Paths[i].File.FvFileName=mX910Apps[i];Paths[i].End=(EFI_DEVICE_PATH_PROTOCOL){0x7f,0xff,4};
  Options[i].FilePath=&Paths[i].File.Header;
 }
 run(-1,FALSE,FALSE);run(-1,FALSE,TRUE);
 for(int i=0;i<5;i++){run(i,FALSE,TRUE);run(i,TRUE,TRUE);}
 Missing=TRUE;assert(X910Launch(0,FALSE)==EFI_NOT_FOUND);
 assert(X910Launch(4,FALSE)==EFI_INVALID_PARAMETER);
 puts("PASS: automatic UFS only; no input or selection alone cannot launch MSD; Enter launches only selected FV app; manual report mode; missing option handled");
 return 0;
}
