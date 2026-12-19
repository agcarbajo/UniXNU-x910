#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <sys/types.h>
#include <sys/stat.h>
#define O_NOFOLLOW_ANY 8
#define O_RDONLY 1
#define O_DIRECTORY 2
#define SYSCTL_INT(...)
typedef void *proc_t;
struct open_args {uint64_t path; int flags;};
struct fstat64_args {int fd; uint64_t ub;};
struct fchown_args {int fd; int uid,gid;};
struct close_args {int fd;};
static int param,logmode,resetflag,mode,missing=-1;
static bool PE_parse_boot_argn(const char *s,int *out,unsigned sz){
 assert(sz==sizeof(int));
 if (!strcmp(s,"sheng-data-persist")) { *out=param;return missing!=0; }
 if (!strcmp(s,"sheng-log")) { *out=logmode;return missing!=1; }
 assert(!strcmp(s,"sheng-data-reset"));*out=resetflag;return resetflag!=0;
}
static int copyout(const void *p,uint64_t q,size_t n){memcpy((void*)q,p,n);return 0;}
static int copyin(uint64_t p,void *q,size_t n){memcpy(q,(void*)p,n);return 0;}
static int open(proc_t,struct open_args *,int32_t *);
static int sys_fstat64(proc_t,struct fstat64_args *,int32_t *);
static int fchown(proc_t,struct fchown_args *,int32_t *);
static int sys_close(proc_t,struct close_args *,int32_t *);
#include "X910SeedOwners.h"
volatile int native_owner_data_status=0,native_owner_data_stage=4,native_owner_data_readonly=0;
volatile uint32_t native_ram_block_x910_ram_mode=1,native_data_persist_state;
volatile uint64_t native_data_persist_first_lba, native_data_persist_loaded, native_data_persist_writes;
uint64_t native_owner_data_seed_size=16ULL<<30;
uint8_t native_owner_data_seed_sha256[32];
unsigned native_ufs_store_mode(void){return mode;}
static int opened,closed,writes,badpath=-1,write_error=-1,stat_error=-1;
static bool expect_pinned=true;
static struct stat64 fake[X910_SEED_DIRS];
static unsigned char scratch[4096];
static int open(proc_t p,struct open_args *a,int32_t *r) {
 (void)p;
 assert(a->flags==(O_RDONLY|O_DIRECTORY|O_NOFOLLOW_ANY));
 if(expect_pinned)assert(!strcmp((char*)a->path,x910_seed_dirs[opened].path));
 if(opened==badpath)return ELOOP;
 *r=opened++;return 0;
}
static int sys_fstat64(proc_t p,struct fstat64_args *a,int32_t *r) {
 (void)p;(void)r;if(a->fd==stat_error)return EIO;
 return copyout(&fake[a->fd],a->ub,sizeof(fake[0]));
}
static int fchown(proc_t p,struct fchown_args *a,int32_t *r) {
 (void)p;(void)r;
 if(expect_pinned){
  assert(opened==X910_SEED_DIRS);
  if(a->fd==write_error)return EIO;
  assert(X910_SERVICES & (1<<a->fd));
 } else {
  assert(opened-closed==1);
  if(a->fd==write_error)return EIO;
 }
 assert(a->uid==(int)x910_seed_dirs[a->fd].uid && a->gid==(int)x910_seed_dirs[a->fd].gid);
 assert(fake[a->fd].st_uid==99 && fake[a->fd].st_gid==99);
 fake[a->fd].st_uid=a->uid;fake[a->fd].st_gid=a->gid;writes++;return 0;
}
static int sys_close(proc_t p,struct close_args *a,int32_t *r) {
 (void)p;(void)r;
 if(expect_pinned)assert(a->fd==opened-closed-1);
 else assert(a->fd==opened-1 && opened-closed==1);
 closed++;return 0;
}
static void reset(void){
 opened=closed=writes=x910_seed_updated=x910_seed_verified=x910_seed_error=x910_seed_original=x910_seed_raw=x910_seed_other=x910_seed_mode=x910_seed_point=0;
 for(unsigned i=0;i<X910_SEED_DIRS;i++)fake[i]=(struct stat64){.st_mode=S_IFDIR|x910_seed_dirs[i].mode,.st_uid=i ? 99 : 501,.st_gid=i ? 99 : 20,.st_dev=42};
}
static void attempt(int expected){
 x910_seed_owners(NULL,(uint64_t)scratch);
 assert(opened==closed && writes==expected);
}
#define BLOCK(x,v) do{__typeof__(x) saved=(x); x=(v);expect_pinned=false;reset();for(unsigned i=0;i<X910_SEED_DIRS;i++){fake[i].st_uid=x910_seed_dirs[i].uid;fake[i].st_gid=x910_seed_dirs[i].gid;}attempt(0);assert(opened==(int)X910_SEED_DIRS && closed==(int)X910_SEED_DIRS);expect_pinned=true;x=saved;}while(0)
int main(void){
 memcpy(native_owner_data_seed_sha256,x910_seed_digest,32);
 BLOCK(param,1);BLOCK(param,2);BLOCK(mode,2);BLOCK(mode,1);BLOCK(logmode,1);BLOCK(resetflag,1);BLOCK(missing,0);BLOCK(missing,1);
 BLOCK(native_data_persist_loaded,1);BLOCK(native_data_persist_writes,1);BLOCK(native_data_persist_first_lba,1);BLOCK(native_data_persist_state,2);
 BLOCK(native_ram_block_x910_ram_mode,0);BLOCK(native_owner_data_stage,3);BLOCK(native_owner_data_status,1);BLOCK(native_owner_data_readonly,1);
 BLOCK(native_owner_data_seed_size,1024);BLOCK(native_owner_data_seed_sha256[0],0);
 {
  int saved_param=param;param=2;expect_pinned=false;reset();
  for(unsigned i=0;i<X910_SEED_DIRS;i++){fake[i].st_uid=x910_seed_dirs[i].uid;fake[i].st_gid=x910_seed_dirs[i].gid;}
  fake[1].st_uid=501;fake[1].st_gid=20;
  fake[13].st_uid=99;fake[13].st_gid=99;
  fake[22].st_uid=99;fake[22].st_gid=99;
  attempt(2);
  assert(x910_seed_updated==((1<<13)|(1<<22)));
  assert(fake[1].st_uid==501 && fake[1].st_gid==20);
  assert(fake[13].st_uid==x910_seed_dirs[13].uid && fake[13].st_gid==x910_seed_dirs[13].gid);
  assert(fake[22].st_uid==x910_seed_dirs[22].uid && fake[22].st_gid==x910_seed_dirs[22].gid);
  expect_pinned=true;param=saved_param;
 }
 reset();fake[13].st_uid=501;fake[13].st_gid=20;attempt(0);assert(x910_seed_error==EINVAL && x910_seed_other==(1<<13));
 reset();fake[15].st_uid=99;fake[15].st_gid=20;attempt(0);assert(x910_seed_error==EINVAL);
 reset();fake[16].st_uid=24;fake[16].st_gid=24;attempt(4);assert(x910_seed_original==(1<<16) && x910_seed_verified==X910_SERVICES);
 reset();fake[22].st_mode=S_IFDIR|0755;attempt(0);assert(x910_seed_error==EINVAL);
 reset();fake[22].st_uid=0;attempt(0);assert(x910_seed_error==EINVAL);
 reset();badpath=20;attempt(0);assert(x910_seed_error==ELOOP);badpath=-1;
 reset();fake[17].st_dev++;attempt(0);assert(x910_seed_error==EINVAL);
 reset();fake[19].st_mode=S_IFLNK|0755;attempt(0);
 reset();fake[21].st_mode=S_IFDIR|0777;attempt(0);
 reset();fake[16].st_gid=444;attempt(0);
 reset();stat_error=20;attempt(0);assert(x910_seed_error==EIO);stat_error=-1;
 reset();write_error=22;attempt(4);assert(x910_seed_verified==(X910_SERVICES & ~(1<<22)) && x910_seed_error==EIO);write_error=-1;
 reset();fake[12].st_mode=S_IFDIR|0777;attempt(5);assert(x910_seed_mode==(1<<12) && x910_seed_updated==X910_SERVICES && x910_seed_verified==x910_seed_updated && !x910_seed_error);
 opened=closed=writes=x910_seed_updated=x910_seed_verified=x910_seed_original=x910_seed_raw=x910_seed_other=x910_seed_mode=0;attempt(0);assert(x910_seed_verified==X910_SERVICES);
 return 0;
}
