from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2]
class LocalUIDStorageTests(unittest.TestCase):
 def test_actual_storage_code_never_replaces_bad_or_existing_identity(self):
  code=r'''
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
typedef char *caddr_t;typedef unsigned u_int;typedef void *vfs_context_t;
struct vnode {int dummy;};typedef struct vnode *vnode_t;
#define NULLVP ((vnode_t)0)
#define VREG 1
#define FREAD 1
#define FWRITE 2
#define O_CREAT 0x200
#define O_EXCL 0x800
#define O_NOFOLLOW 0x100
#define UIO_READ 1
#define UIO_WRITE 2
#define UIO_SYSSPACE 0
#define IO_UNIT 1
#define IO_SYNC 2
struct vnode_attr {unsigned va_uid,va_mode;uint64_t va_nlink,va_data_size;};
#define VATTR_INIT(a) memset(a,0,sizeof(*(a)))
#define VATTR_WANTED(a,f) ((void)0)
#define VATTR_IS_SUPPORTED(a,f) (supported)
static int exists,uid,opens,writes,rng_calls,zero_random,short_write,open_error,supported=1,type=VREG;
static unsigned owner,mode=0600;static uint64_t links=1,length;static unsigned char disk[32];static struct vnode node;
static void cc_clear(size_t n,void*p){volatile unsigned char*v=(volatile unsigned char*)p;while(n--)*v++=0;}
static vfs_context_t vfs_context_current(void){return (void*)1;}
static void *vfs_context_ucred(vfs_context_t c){return c;}
static void *vfs_context_proc(vfs_context_t c){return c;}
static unsigned kauth_cred_getuid(void*c){(void)c;return (unsigned)uid;}
static int vnode_getattr(vnode_t v,struct vnode_attr*a,vfs_context_t c){(void)v;(void)c;a->va_uid=owner;a->va_mode=mode;a->va_nlink=links;a->va_data_size=length;return 0;}
static int vnode_vtype(vnode_t v){(void)v;return type;}
static int vnode_open(const char*p,int flags,int requested_mode,int a,vnode_t*out,vfs_context_t c){
 (void)p;(void)a;(void)c;opens++;assert(flags&O_NOFOLLOW);
 if(open_error)return open_error;
 if(flags&O_CREAT){assert(flags&O_EXCL);assert(!(flags&0x400));if(exists)return EEXIST;exists=1;owner=0;mode=requested_mode;links=1;length=0;}
 else if(!exists)return ENOENT;
 *out=&node;return 0;
}
static int vnode_close(vnode_t v,int f,vfs_context_t c){(void)v;(void)f;(void)c;return 0;}
static void read_random(void*p,u_int n){rng_calls++;memset(p,zero_random?0:0x42,n);}
static int vn_rdwr(int dir,vnode_t v,caddr_t p,int n,long offset,int space,int flags,void*cred,int*remaining,void*proc){
 (void)v;(void)space;(void)cred;(void)proc;assert(n==32 && offset==0);*remaining=0;
 if(dir==UIO_READ){memcpy(p,disk,32);return 0;}
 assert(dir==UIO_WRITE && (flags&IO_UNIT) && (flags&IO_SYNC));writes++;
 if(short_write){memcpy(disk,p,16);length=16;*remaining=16;}else{memcpy(disk,p,32);length=32;}
 return 0;
}
#include "SOURCE"
static void zero(const unsigned char*p){for(unsigned i=0;i<32;i++)assert(p[i]==0);}
int main(void){unsigned char out[32];
 assert(x910_local_uid_read_or_create(out)==0 && exists && length==32 && mode==0600 && owner==0 && writes==1 && rng_calls==1);
 for(unsigned i=0;i<32;i++)assert(out[i]==0x42 && disk[i]==0x42);
 x910_local_uid_file_created=0;assert(x910_local_uid_read_or_create(out)==0 && writes==1 && rng_calls==1 && !x910_local_uid_file_created);
 mode=0644;assert(x910_local_uid_read_or_create(out)==EPERM);zero(out);assert(writes==1 && rng_calls==1 && disk[0]==0x42);
 mode=0600;length=31;assert(x910_local_uid_read_or_create(out)==EPERM);zero(out);assert(writes==1 && rng_calls==1);
 length=32;links=2;assert(x910_local_uid_read_or_create(out)==EPERM);zero(out);links=1;
 uid=501;int before=opens;assert(x910_local_uid_read_or_create(out)==EACCES && opens==before);zero(out);uid=0;
 open_error=ELOOP;assert(x910_local_uid_read_or_create(out)==ELOOP);zero(out);assert(writes==1 && rng_calls==1);open_error=0;
 exists=0;zero_random=1;assert(x910_local_uid_read_or_create(out)==EIO && !exists && writes==1);zero(out);
 zero_random=0;short_write=1;assert(x910_local_uid_read_or_create(out)==EIO && exists && length==16);zero(out);
 before=rng_calls;assert(x910_local_uid_read_or_create(out)==EPERM && rng_calls==before);zero(out);
 exists=1;length=32;memset(disk,0,32);assert(x910_local_uid_read_or_create(out)==EIO);zero(out);
}
'''.replace('SOURCE',str(ROOT/'diagnostics/software-aes27/LocalUIDRoot.c'))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)
   for name in ['sys/types.h','sys/systm.h','sys/errno.h','sys/fcntl.h','sys/vnode.h','sys/uio.h','sys/kauth.h','sys/random.h','corecrypto/cc.h']:
    f=p/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('')
   (p/'sys/errno.h').write_text('#include_next <sys/errno.h>\n')
   (p/'check.c').write_text(code)
   r=subprocess.run([shutil.which('clang'),'-O2','-fsanitize=address,undefined','-I',str(p),str(p/'check.c'),'-o',str(p/'check')],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
   r=subprocess.run([str(p/'check')],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__':unittest.main()
