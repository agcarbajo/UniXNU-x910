// Appended to the common UEFI mock by test_boot_policy.py.
static PATH Paths[3];
static EFI_BOOT_MANAGER_LOAD_OPTION Options[3];
static EFI_LOADED_IMAGE_PROTOCOL Loaded;
static unsigned Starts,Apps[8],Modes[8],MissingStorage,MenuFree,RejectMenu;
static jmp_buf End;
static BOOLEAN UiOwned;
static BOOLEAN X910SetFrameBufferUiOwner(BOOLEAN owned) {BOOLEAN prev=UiOwned;UiOwned=owned;return prev;}
static EFI_GUID StorageGuid={0xbca70ba6,0x14f4,0x4b78,{0xa5,0xbc,0x68,0xdc,0x41,0x80,0x2a,0x26}};
static EFI_GUID UniXnuGuid={0x9b665204,0xa133,0x47a2,{0x93,0x96,0x9e,0x2b,0x37,0x0a,0x4e,0x25}};
static EFI_BOOT_MANAGER_LOAD_OPTION *EfiBootManagerGetLoadOptions(UINTN *n,int type) {
 assert(type==0);*n=MissingStorage?1:2;return MissingStorage?Options+1:Options;
}
static VOID EfiBootManagerFreeLoadOptions(EFI_BOOT_MANAGER_LOAD_OPTION *o,UINTN n) {
 assert(o==(MissingStorage?Options+1:Options) && n==(MissingStorage?1:2));
}
static EFI_STATUS EfiBootManagerGetBootManagerMenu(EFI_BOOT_MANAGER_LOAD_OPTION *o) {
 if(RejectMenu) { return EFI_NOT_FOUND; }
 *o=Options[2];return 0;
}
static VOID EfiBootManagerFreeLoadOption(EFI_BOOT_MANAGER_LOAD_OPTION *o) {
 assert(o->FilePath==Options[2].FilePath);MenuFree++;
}
static EFI_STATUS load(BOOLEAN policy,EFI_HANDLE parent,EFI_DEVICE_PATH_PROTOCOL *path,VOID *buf,UINTN size,EFI_HANDLE *out) {
 assert(!policy && parent==gImageHandle && !buf && !size);
 for(unsigned i=0;i<3;i++) {
  if(path==Options[i].FilePath){*out=(VOID *)(uintptr_t)(i+1);return 0;}
 }
 abort();
}
static EFI_STATUS handle(EFI_HANDLE h,EFI_GUID *g,VOID **out) {
 assert((uintptr_t)h>=1 && (uintptr_t)h<=3 && g==&gEfiLoadedImageProtocolGuid);*out=&Loaded;return 0;
}
static EFI_STATUS start(EFI_HANDLE h,VOID *a,VOID *b) {
 unsigned app=(unsigned)(uintptr_t)h-1;assert(!a&&!b&&Starts<8);
 Apps[Starts]=app;
 Modes[Starts]=Loaded.LoadOptions?1:0;
 assert(UiOwned==(app!=0));
 if(app==0)assert(Loaded.LoadOptionsSize==sizeof(L"X910-DISCOVER-ONLY") && !memcmp(Loaded.LoadOptions,L"X910-DISCOVER-ONLY",sizeof(L"X910-DISCOVER-ONLY")));
 else assert(!Loaded.LoadOptions && !Loaded.LoadOptionsSize);
 Starts++;
 // Simulate successful native UI exit once, then stop on its second opening.
 if(app==2 && MenuFree)return EFI_NOT_FOUND;
 return 0;
}
static EFI_STATUS unload(EFI_HANDLE h) {(void)h;abort();}
static EFI_STATUS watchdog(UINTN a,UINTN b,UINTN c,VOID *d) {assert(!a&&!b&&!c&&!d);return 0;}
static VOID stall(UINTN us) {assert(us==1000000);longjmp(End,1);}
static VOID run(BOOLEAN maintenance) {
 Starts=MenuFree=0;UiOwned=FALSE;
 if(!setjmp(End))X910NativeBoot(maintenance);
 unsigned i=0;
 if(!MissingStorage)assert(Apps[i]==0 && Modes[i++]==1);
 if(!maintenance)assert(Apps[i]==1 && Modes[i++]==0);
 if(!RejectMenu) {
  assert(Apps[i]==2 && Modes[i++]==0);assert(Apps[i]==1 && Modes[i++]==0);
  assert(Apps[i]==2 && Modes[i++]==0 && MenuFree==2);
 }
 assert(i==Starts);
 assert(!UiOwned);
}
int main(void) {
 (void)gST;
 Services=(SERVICES){load,handle,start,unload,watchdog,stall};
 for(unsigned i=0;i<3;i++) {
  Paths[i].File.Header=(EFI_DEVICE_PATH_PROTOCOL){4,6,sizeof(MEDIA_FW_VOL_FILEPATH_DEVICE_PATH)};
  Paths[i].File.FvFileName=i==0?StorageGuid:UniXnuGuid;
  Paths[i].End=(EFI_DEVICE_PATH_PROTOCOL){0x7f,0xff,4};Options[i].FilePath=&Paths[i].File.Header;
 }
 run(FALSE);run(TRUE);MissingStorage=1;run(FALSE);RejectMenu=1;run(FALSE);
 puts("PASS: discovery-only then native UniXNU without firmware marker; exit opens original UEFI menu; maintenance shortcut; missing storage and failed native menu handled; no MSD launch");
 return 0;
}
