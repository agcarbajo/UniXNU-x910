// SPDX-License-Identifier: BSD-2-Clause-Patent
// Explicitly enabled local software root. It never claims Apple hardware origin.
#include <pexpert/pexpert.h>
extern "C" int x910_local_uid_read_or_create(unsigned char [32]);
extern "C" volatile unsigned x910_local_uid_file_created, x910_local_uid_file_loaded;
extern "C" volatile int x910_local_uid_file_error;
extern "C" const unsigned char x910_uid2201_public_context[16];
extern "C" const unsigned char x910_uid2204_public_context[16];
static unsigned char x910_software_uid_root[32], x910_software_uid2201[16], x910_software_uid2204[16];
static uint32_t x910_software_uid_ready, x910_software_uid_enabled;
static IOReturn x910_prepare_software_uid(void) {
    int enabled=0;
    if (!PE_parse_boot_argn("-xu",&enabled,sizeof(enabled)) || !enabled) return kIOReturnSuccess;
    x910_software_uid_enabled=1;
    if (__atomic_load_n(&x910_software_uid_ready,__ATOMIC_ACQUIRE)) return kIOReturnSuccess;
    int error=x910_local_uid_read_or_create(x910_software_uid_root);
    if (error) return kIOReturnNotReady;
    aes_encrypt_ctx context;
    unsigned char iv[16]={0};
    int result=aes_encrypt_key(x910_software_uid_root,32,&context);
    if (!result) result=aes_encrypt_cbc(x910_uid2201_public_context,iv,1,x910_software_uid2201,&context);
    cc_clear(sizeof(iv),iv);
    if (!result) result=aes_encrypt_cbc(x910_uid2204_public_context,iv,1,x910_software_uid2204,&context);
    cc_clear(sizeof(context),&context);cc_clear(sizeof(iv),iv);
    if (result) {
        cc_clear(sizeof(x910_software_uid_root),x910_software_uid_root);
        cc_clear(sizeof(x910_software_uid2201),x910_software_uid2201);
        cc_clear(sizeof(x910_software_uid2204),x910_software_uid2204);
        return kIOReturnError;
    }
    __atomic_store_n(&x910_software_uid_ready,1,__ATOMIC_RELEASE);
    return kIOReturnSuccess;
}
static bool x910_software_source_supported(unsigned selector) {
    selector&=0x7fffffffU;
    return !selector || (__atomic_load_n(&x910_software_uid_ready,__ATOMIC_ACQUIRE) &&
        (selector==2000 || selector==2201 || selector==2204));
}
static bool x910_resolve_software_key(const IOAESKeyData &input,IOAESKeyData &resolved) {
    unsigned selector=input.selector&0x7fffffffU;
    if (!selector) {resolved=input;resolved.selector=0;return true;}
    if (!__atomic_load_n(&x910_software_uid_ready,__ATOMIC_ACQUIRE)) return false;
    memset(&resolved,0,sizeof(resolved));
    if (selector==2000) {resolved.bits=256;memcpy(resolved.bytes,x910_software_uid_root,32);return true;}
    if (selector==2201) {resolved.bits=128;memcpy(resolved.bytes,x910_software_uid2201,16);return true;}
    if (selector==2204) {resolved.bits=128;memcpy(resolved.bytes,x910_software_uid2204,16);return true;}
    return false;
}
