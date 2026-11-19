// SPDX-License-Identifier: BSD-2-Clause-Patent
// Local SOFTWARE diagnostic root, not an Apple fused UID or attestation key.
#include <sys/types.h>
#include <sys/systm.h>
#include <sys/errno.h>
#include <sys/fcntl.h>
#include <sys/vnode.h>
#include <sys/uio.h>
#include <sys/kauth.h>
#include <sys/random.h>
#include <corecrypto/cc.h>

volatile unsigned x910_local_uid_file_created;
volatile unsigned x910_local_uid_file_loaded;
volatile int x910_local_uid_file_error;
static const char uid_path[] = "/private/var/ngpu/etc/x910/x910-sw-uid-diagnostic-v1.key";

static int validate(vnode_t vp, vfs_context_t ctx) {
    struct vnode_attr a;
    VATTR_INIT(&a);
    VATTR_WANTED(&a, va_uid); VATTR_WANTED(&a, va_mode);
    VATTR_WANTED(&a, va_nlink); VATTR_WANTED(&a, va_data_size);
    int error=vnode_getattr(vp,&a,ctx);
    if (error) return error;
    if (vnode_vtype(vp)!=VREG || !VATTR_IS_SUPPORTED(&a,va_uid) ||
        !VATTR_IS_SUPPORTED(&a,va_mode) || !VATTR_IS_SUPPORTED(&a,va_nlink) ||
        !VATTR_IS_SUPPORTED(&a,va_data_size) || a.va_uid!=0 ||
        (a.va_mode&07777)!=0600 || a.va_nlink!=1 || a.va_data_size!=32) return EPERM;
    return 0;
}
static int read_root(unsigned char out[32], vfs_context_t ctx) {
    vnode_t vp=NULLVP;
    int error=vnode_open(uid_path,FREAD|O_NOFOLLOW,0,0,&vp,ctx);
    if (error) return error;
    error=validate(vp,ctx);
    if (!error) {
        int remaining=0;
        error=vn_rdwr(UIO_READ,vp,(caddr_t)out,32,0,UIO_SYSSPACE,0,
            vfs_context_ucred(ctx),&remaining,vfs_context_proc(ctx));
        if (!error && remaining) error=EIO;
    }
    if (!error) {
        unsigned nonzero=0;for(unsigned i=0;i<32;++i) nonzero|=out[i];
        if (!nonzero) error=EIO;
    }
    int closed=vnode_close(vp,FREAD,ctx);
    return error?error:closed;
}
int x910_local_uid_read_or_create(unsigned char out[32]);
int x910_local_uid_read_or_create(unsigned char out[32]) {
    vfs_context_t ctx=vfs_context_current();
    unsigned char fresh[32]={0};
    int error;
    cc_clear(32,out);
    if (kauth_cred_getuid(vfs_context_ucred(ctx))!=0) {error=EACCES;goto finish;}
    error=read_root(out,ctx);
    if (!error) goto loaded;
    // Never replace a malformed, inaccessible or existing identity file.
    if (error!=ENOENT) goto finish;
    read_random(fresh,sizeof(fresh));
    unsigned nonzero=0;for(unsigned i=0;i<sizeof(fresh);++i) nonzero|=fresh[i];
    if (!nonzero) {error=EIO;goto finish;}
    vnode_t vp=NULLVP;
    error=vnode_open(uid_path,FREAD|FWRITE|O_CREAT|O_EXCL|O_NOFOLLOW,0600,0,&vp,ctx);
    if (error==EEXIST) {error=read_root(out,ctx);if(!error)goto loaded;goto finish;}
    if (error) goto finish;
    int remaining=0;
    error=vn_rdwr(UIO_WRITE,vp,(caddr_t)fresh,32,0,UIO_SYSSPACE,IO_UNIT|IO_SYNC,
        vfs_context_ucred(ctx),&remaining,vfs_context_proc(ctx));
    if (!error && remaining) error=EIO;
    if (!error) error=validate(vp,ctx);
    int closed=vnode_close(vp,FREAD|FWRITE,ctx);
    if (!error) error=closed;
    if (error) goto finish;
    // Read back internally. Only success/failure is exposed, never bytes or hashes.
    error=read_root(out,ctx);
    if (!error && memcmp(out,fresh,32)) error=EIO;
    if (error) goto finish;
    x910_local_uid_file_created=1;
loaded:
    x910_local_uid_file_loaded=1;
finish:
    cc_clear(sizeof(fresh),fresh);
    if (error) cc_clear(32,out);
    x910_local_uid_file_error=error;
    return error;
}
