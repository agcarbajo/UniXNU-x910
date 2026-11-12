from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_mass_storage import MOCK,ROOT

class ReadOnlyMassStorageTests(unittest.TestCase):
    def test_actual_ro_assignment_start_and_error_cleanup(self):
        mock=MOCK.replace('typedef struct { MEDIA *Media; } EFI_BLOCK_IO_PROTOCOL;',r'''
typedef uint64_t EFI_LBA;
typedef MEDIA EFI_BLOCK_IO_MEDIA;
typedef struct BLOCK EFI_BLOCK_IO_PROTOCOL;
struct BLOCK {
 MEDIA *Media;
 EFI_STATUS (*Reset)(EFI_BLOCK_IO_PROTOCOL *,BOOLEAN);
 EFI_STATUS (*ReadBlocks)(EFI_BLOCK_IO_PROTOCOL *,UINT32,EFI_LBA,UINTN,VOID *);
 EFI_STATUS (*WriteBlocks)(EFI_BLOCK_IO_PROTOCOL *,UINT32,EFI_LBA,UINTN,VOID *);
 EFI_STATUS (*FlushBlocks)(EFI_BLOCK_IO_PROTOCOL *);
};
''').replace('#define EFI_NOT_READY E(5)', '#define EFI_NOT_READY E(5)\n#define EFI_WRITE_PROTECTED E(6)\n#define EFI_INVALID_PARAMETER E(7)')
        mock=mock.replace('Starts++; return 0;',r'''Starts++;
for(unsigned i=0;i<6;i++) {
 assert(Slots[i] && Slots[i]!=&Disk[i].Block && Slots[i]->Media->ReadOnly);
 assert(Slots[i]->WriteBlocks && Slots[i]->WriteBlocks(Slots[i],0,0,4096,NULL)==EFI_WRITE_PROTECTED);
} return 0;''')
        mock=mock.replace('return EFI_NOT_READY;', 'return EFI_DEVICE_ERROR;')
        mock='#include <setjmp.h>\nstatic jmp_buf HoldJump; static int HoldGuard;\n'+mock
        mock=mock.replace('static void stall(UINTN t) { (void)t; }',
                          'static void stall(UINTN t) { (void)t; if(HoldGuard) longjmp(HoldJump,1); }')
        strip=lambda text:re.sub(r'^#include[^\n]*\n','',text,flags=re.M)
        source=strip((ROOT/'firmware/MassStorage.c').read_text())
        header=strip((ROOT/'firmware/ReadOnlyBlockIo.h').read_text())
        wrapper=(ROOT/'firmware/MassStorageReadOnly.c').read_text().split('#undef MassStorageEntry',1)[1]
        wrapper=wrapper.replace('MassStorageEntry (IN','X910GuardedEntry (IN').replace('X910ReadOnlyMain (ImageHandle, SystemTable)','MassStorageEntry (ImageHandle, SystemTable)')
        cases=r'''
static unsigned SourceWrites;
static EFI_STATUS read_source(EFI_BLOCK_IO_PROTOCOL *t,UINT32 id,EFI_LBA lba,UINTN n,VOID *b) {
 (void)t;(void)id;(void)lba;(void)n;(void)b;return 0;
}
static EFI_STATUS write_source(EFI_BLOCK_IO_PROTOCOL *t,UINT32 id,EFI_LBA lba,UINTN n,VOID *b) {
 (void)t;(void)id;(void)lba;(void)n;(void)b;SourceWrites++;return 0;
}
static void setup(void) {
 assert(mAssigned==0);memset(Disk,0,sizeof(Disk));memset(Slots,0,sizeof(Slots));
 DiskCount=6;Capacity=16;FailQuery=0;FailSlot=-1;FailStop=0;Starts=0;Assigns=0;Clears=0;
 for(unsigned i=0;i<6;i++) {
  Disk[i].Block.Media=&Disk[i].Media;Disk[i].Block.ReadBlocks=read_source;Disk[i].Block.WriteBlocks=write_source;
  Disk[i].Media.MediaPresent=1;Disk[i].Media.BlockSize=4096;Disk[i].Media.LastBlock=100+i;
  Disk[i].Path.Vendor.Header=(EFI_DEVICE_PATH_PROTOCOL){1,4,sizeof(VENDOR_DEVICE_PATH)};
  Disk[i].Path.Vendor.Guid.value=i;Disk[i].Path.End=(EFI_DEVICE_PATH_PROTOCOL){0x7f,0xff,4};
 }
}
int main(void) {
 Services=(SERVICES){locate,handle,protocol,waitkey,watchdog,stall};gST->ConIn=NULL;
 setup();assert(MassStorageEntry(NULL,gST)==EFI_DEVICE_ERROR);
 assert(Starts==1 && Assigns==6 && Clears==6 && mAssigned==0 && SourceWrites==0);
 setup();FailSlot=3;assert(MassStorageEntry(NULL,gST)==EFI_DEVICE_ERROR);
 assert(Starts==0 && Clears==4 && mAssigned==0 && SourceWrites==0);
 setup();FailStop=1;assert(MassStorageEntry(NULL,gST)==EFI_DEVICE_ERROR);
 assert(mAssigned==6 && Slots[0] && Slots[0]->Media->ReadOnly);
 assert(Slots[0]->WriteBlocks(Slots[0],0,0,4096,NULL)==EFI_WRITE_PROTECTED && SourceWrites==0);
 FailStop=0;assert(MassStorageEntry(NULL,gST)==EFI_DEVICE_ERROR);
 assert(mAssigned==0 && SourceWrites==0);
 setup();FailStop=1;HoldGuard=1;
 if(!setjmp(HoldJump)) { X910GuardedEntry(NULL,gST); assert(!"must hold live proxies, never return to CoreStartImage"); }
 HoldGuard=0;assert(mAssigned==6 && Slots[0]->Media->ReadOnly && SourceWrites==0);
 FailStop=0;assert(X910GuardedEntry(NULL,gST)==EFI_DEVICE_ERROR);
 assert(mAssigned==0 && SourceWrites==0);
 puts("PASS: six RO proxies assigned and auto-started without ConIn; assignment/event/stop errors and reentry preserve write protection");
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'ro.c').write_text(mock+header+'\n#define X910_MSD_RO_AUTO 1\n'+source+wrapper+cases)
            subprocess.run(['cc','-std=c11','-g','-fsanitize=address,undefined','-o',str(p/'ro'),str(p/'ro.c')],check=True)
            subprocess.run([str(p/'ro')],check=True)

if __name__=='__main__':unittest.main()
