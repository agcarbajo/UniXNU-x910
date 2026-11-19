// X910 diagnostic integration. The existing CBC implementation above is unchanged.
#include <sys/sysctl.h>
#include <pexpert/pexpert.h>
#include <mach/kmod.h>
extern "C" kmod_info_t g_kernel_kmod_info;
extern "C" void x910_native_aes_meta_init(void) __asm__("__GLOBAL__sub_I_NativeAES.cpp");
static uint32_t x910_software_aes_once;
static int x910_software_aes_stage;
static IOReturn x910_software_aes_result;
static NativeAES *x910_software_aes_provider;
extern "C" void x910_start_software_aes(void);
extern "C" void x910_start_software_aes(void) {
    int enabled=0;
    int uid=0;
    (void)PE_parse_boot_argn("-xa", &enabled, sizeof(enabled));
    (void)PE_parse_boot_argn("-xu", &uid, sizeof(uid));
    if (!enabled && !uid) return;
    if (!__sync_bool_compare_and_swap(&x910_software_aes_once,0,1)) return;
    x910_software_aes_stage=1;
    const OSSymbol *name=OSSymbol::withCString("IOAESAccelerator");
    const OSMetaClass *parent=name?OSMetaClass::getMetaClassWithName(name):nullptr;
    OSSafeReleaseNULL(name);
    if (!parent || parent->getClassSize()!=0x120) {
        x910_software_aes_result=kIOReturnNotFound;
        __atomic_store_n(&x910_software_aes_once,0,__ATOMIC_RELEASE); return;
    }
    if (uid && !x910_software_uid_ready) {
        if (!g_crypto_funcs || !g_crypto_funcs->ccaes_cbc_encrypt) {
            x910_software_aes_result=kIOReturnNotReady;
            __atomic_store_n(&x910_software_aes_once,0,__ATOMIC_RELEASE); return;
        }
        x910_software_aes_result=x910_prepare_software_uid();
        if (x910_software_aes_result) {
            __atomic_store_n(&x910_software_aes_once,0,__ATOMIC_RELEASE); return;
        }
    }
    void *handle=OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) {x910_software_aes_result=kIOReturnNoResources;return;}
    x910_native_aes_meta_init();
    x910_software_aes_result=OSMetaClass::postModLoad(handle);
    if (x910_software_aes_result) return;
    x910_software_aes_stage=2;
    NativeAES *service=new NativeAES;
    if (!service) {x910_software_aes_result=kIOReturnNoMemory;return;}
    if (!service->init()) {service->release();x910_software_aes_result=kIOReturnError;return;}
    IOService *root=IOService::getServiceRoot();
    if (!root || !service->attach(root)) {service->release();x910_software_aes_result=kIOReturnNotAttached;return;}
    x910_software_aes_stage=3;
    if (!service->start(root)) {
        service->detach(root);service->release();x910_software_aes_result=kIOReturnError;return;
    }
    x910_software_aes_provider=service;
    x910_software_aes_stage=4;
    x910_software_aes_result=kIOReturnSuccess;
}
extern "C" int x910_software_aes_metadata(char *line, size_t length);
extern "C" int x910_software_aes_metadata(char *line, size_t length) {
    int written=snprintf(line,length,"software_aes_v1 stage=%d result=0x%x kat=%u interface=%u registered=%u completed=%u unsupported_key=%u software_explicit_keys_only=%u device_key_requests=%u other_nonzero_key_requests=%u unsupported_operation_requests=%u rejected_key_kind=%u rejected_operation_kind=%u flagged_software_requests=%u local_software_uid=%u uid_ready=%u uid_file_created=%u uid_file_loaded=%u uid_file_error=%d rejected_actor=%u uid2204_calls=%u\n",
        x910_software_aes_stage,(unsigned)x910_software_aes_result,
        native_aes_kat_status,native_aes_interface_status,native_aes_registered,
        native_aes_completed,native_aes_unsupported_key,x910_software_uid_enabled?0U:1U,
        native_aes_device_key_requests,native_aes_other_nonzero_key_requests,native_aes_unsupported_operation_requests,
        native_aes_last_rejected_key_kind,native_aes_last_rejected_operation_kind,native_aes_flagged_software_requests,
        x910_software_uid_enabled,x910_software_uid_ready,x910_local_uid_file_created,x910_local_uid_file_loaded,x910_local_uid_file_error,
        native_aes_last_rejected_actor,native_aes_2204_completed);
    return written>0 && (size_t)written<length ? written : -ENOSPC;
}
static int x910_software_aes_read SYSCTL_HANDLER_ARGS {
    if (req->newptr) return EPERM;
    char line[512];int n=x910_software_aes_metadata(line,sizeof(line));
    if (n<0) return ENOSPC;
    return SYSCTL_OUT(req,line,n+1);
}
SYSCTL_PROC(_kern, OID_AUTO, x910_software_aes, CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,
    nullptr,0,x910_software_aes_read,"A","Software AES known-answer and registration metadata only");
