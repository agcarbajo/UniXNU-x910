// SPDX-License-Identifier: MIT
// AuthKit / GrandSlam / AppleAccount / CDP compatibility module for SM-X910 iPadOS 27.

#import "x910_compat_core.h"
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static BOOL x910_ret_no(id self, SEL _cmd) { (void)self; (void)_cmd; return NO; }
static BOOL x910_ret_yes(id self, SEL _cmd) { (void)self; (void)_cmd; return YES; }

static _Thread_local int tInBaaHook = 0;
static _Thread_local int tInAiasHook = 0;
static _Thread_local int tInApsProbe = 0;
static int64_t gLastReprovSec = 0;
static NSString *gCachedGsaCi = nil;
static NSString *gCachedGsaDevId = nil;
static NSString *gCachedGsaLu = nil;
static int64_t gCachedGsaTs = 0;
static os_unfair_lock gGsaCacheLock = OS_UNFAIR_LOCK_INIT;

static BOOL x910_get_cached_gsa(NSString *__autoreleasing *ciOut,
                                NSString *__autoreleasing *didOut,
                                NSString *__autoreleasing *luOut) {
    int64_t now = (int64_t)time(NULL);
    os_unfair_lock_lock(&gGsaCacheLock);
    if (gCachedGsaTs > 0 && (now - gCachedGsaTs) < 60 && gCachedGsaCi.length > 0 && gCachedGsaDevId.length > 0) {
        if (ciOut) *ciOut = gCachedGsaCi;
        if (didOut) *didOut = gCachedGsaDevId;
        if (luOut) *luOut = gCachedGsaLu;
        os_unfair_lock_unlock(&gGsaCacheLock);
        return YES;
    }
    os_unfair_lock_unlock(&gGsaCacheLock);

    NSDictionary *ani = x910_ani_get("/anisette", NULL);
    NSString *ci = [ani[@"X-X910-GSA-Client-Info"] isKindOfClass:NSString.class] ? ani[@"X-X910-GSA-Client-Info"] : nil;
    NSString *did = [ani[@"X-X910-GSA-Device-Id"] isKindOfClass:NSString.class] ? ani[@"X-X910-GSA-Device-Id"] : nil;
    NSString *lu = [ani[@"X-Apple-I-MD-LU"] isKindOfClass:NSString.class] ? ani[@"X-Apple-I-MD-LU"] : nil;
    if (!ci.length || !did.length) return NO;

    os_unfair_lock_lock(&gGsaCacheLock);
    gCachedGsaCi = [ci copy];
    gCachedGsaDevId = [did copy];
    gCachedGsaLu = [lu copy];
    gCachedGsaTs = now;
    os_unfair_lock_unlock(&gGsaCacheLock);
    if (ciOut) *ciOut = ci;
    if (didOut) *didOut = did;
    if (luOut) *luOut = lu;
    return YES;
}

static BOOL x910_trigger_reprovision(const char *tag) {
    int64_t now = (int64_t)time(NULL);
    int64_t prev = __atomic_load_n(&gLastReprovSec, __ATOMIC_ACQUIRE);
    if (prev > 0 && (now - prev) < 15) {
        return x910_ani_get("/anisette", NULL) != nil;
    }
    if (!__atomic_compare_exchange_n(&gLastReprovSec, &prev, now, false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED)) {
        return x910_ani_get("/anisette", NULL) != nil;
    }
    int st = 0;
    NSDictionary *r = x910_ani_get("/reprovision", &st);
    os_unfair_lock_lock(&gGsaCacheLock);
    gCachedGsaTs = 0;
    os_unfair_lock_unlock(&gGsaCacheLock);
    x910_diag("[%s] reprovision(%s) http=%d ok=%d", gProcName, tag ?: "req", st, r != nil);
    return r != nil || x910_ani_get("/anisette", NULL) != nil;
}

static id x910_build_ak_anisette(NSDictionary *ani) {
    if (!ani) ani = x910_ani_get("/anisette", NULL);
    if (!ani) return nil;
    Class cls = objc_getClass("AKAnisetteData");
    if (!cls) return nil;
    id obj = ((id (*)(id, SEL))objc_msgSend)((id)cls, sel_registerName("alloc"));
    obj = obj ? ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("init")) : nil;
    if (!obj) return nil;
    NSString *mid = ani[@"X-Apple-I-MD-M"];
    NSString *otp = ani[@"X-Apple-I-MD"];
    NSString *rinfoStr = ani[@"X-Apple-I-MD-RINFO"] ?: @"17106176";
    uint64_t rinfo = strtoull(rinfoStr.UTF8String, NULL, 10);
    if (mid) ((void (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("setMachineID:"), mid);
    if (otp) ((void (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("setOneTimePassword:"), otp);
    ((void (*)(id, SEL, uint64_t))objc_msgSend)(obj, sel_registerName("setRoutingInfo:"), rinfo);
    return obj;
}

static id x910_build_ak_attestation(NSDictionary *ani) {
    if (!ani) ani = x910_ani_get("/anisette", NULL);
    if (!ani) return nil;
    Class cls = objc_getClass("AKAttestationData");
    if (!cls) return nil;
    NSMutableDictionary *d = [NSMutableDictionary dictionaryWithCapacity:4];
    for (NSString *k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU"]) {
        if ([ani[k] isKindOfClass:NSString.class] && [(NSString *)ani[k] length] > 0) d[k] = ani[k];
    }
    if (!d[@"X-Apple-I-MD"] || !d[@"X-Apple-I-MD-M"]) return nil;
    id obj = ((id (*)(id, SEL))objc_msgSend)((id)cls, sel_registerName("alloc"));
    return obj ? ((id (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("initWithDictionary:"), d) : nil;
}

static BOOL x910_baa_has_fields(id obj) {
    if (!obj) return NO;
    SEL sMid = sel_registerName("machineID");
    SEL sOtp = sel_registerName("oneTimePassword");
    if (![obj respondsToSelector:sMid] || ![obj respondsToSelector:sOtp]) return NO;
    id mid = ((id (*)(id, SEL))objc_msgSend)(obj, sMid);
    id otp = ((id (*)(id, SEL))objc_msgSend)(obj, sOtp);
    return [mid isKindOfClass:NSString.class] && [(NSString *)mid length] > 0 &&
           [otp isKindOfClass:NSString.class] && [(NSString *)otp length] > 0;
}

static void x910_baa_populate(id baa, NSDictionary *ani) {
    if (!baa) return;
    if (!ani) ani = x910_ani_get("/anisette", NULL);
    if (!ani) return;
    NSString *mid = ani[@"X-Apple-I-MD-M"];
    NSString *otp = ani[@"X-Apple-I-MD"];
    if (![mid isKindOfClass:NSString.class] || !mid.length || ![otp isKindOfClass:NSString.class] || !otp.length) return;
    NSString *rinfoStr = ani[@"X-Apple-I-MD-RINFO"] ?: @"17106176";
    uint64_t rinfo = strtoull(rinfoStr.UTF8String, NULL, 10);
    if ([baa respondsToSelector:sel_registerName("setMachineID:")])
        ((void (*)(id, SEL, id))objc_msgSend)(baa, sel_registerName("setMachineID:"), mid);
    if ([baa respondsToSelector:sel_registerName("setOneTimePassword:")])
        ((void (*)(id, SEL, id))objc_msgSend)(baa, sel_registerName("setOneTimePassword:"), otp);
    if ([baa respondsToSelector:sel_registerName("setRoutingInfo:")])
        ((void (*)(id, SEL, uint64_t))objc_msgSend)(baa, sel_registerName("setRoutingInfo:"), rinfo);
    if ([baa respondsToSelector:sel_registerName("setClientOrHostExcludesBAA:")])
        ((void (*)(id, SEL, BOOL))objc_msgSend)(baa, sel_registerName("setClientOrHostExcludesBAA:"), YES);
}

static id x910_build_ak_baa(NSDictionary *ani) {
    if (!ani) ani = x910_ani_get("/anisette", NULL);
    id akd = x910_build_ak_anisette(ani);
    if (!akd) return nil;
    Class cls = objc_getClass("AKBAAAttestationData");
    if (!cls) return nil;
    id obj = ((id (*)(id, SEL))objc_msgSend)((id)cls, sel_registerName("alloc"));
    obj = obj ? ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("init")) : nil;
    if (!obj) return nil;
    if ([obj respondsToSelector:sel_registerName("updateFromAnisetteData:")]) {
        ((void (*)(id, SEL, id))objc_msgSend)(obj, sel_registerName("updateFromAnisetteData:"), akd);
    }
    x910_baa_populate(obj, ani);
    return obj;
}

// ---- AKStrongDeviceIdentitySigner & AKBAAAttestationData ----
static IMP gOrigShouldExclBaa, gOrigBaaUpdate, gOrigBaaEncode, gOrigBaaAllHdrs;
static BOOL gHookShouldExclBaa, gHookBaaUpdate, gHookBaaEncode, gHookBaaAllHdrs;

static void x910_should_excl_baa(id self, SEL _cmd, id proc, id host, void (^comp)(BOOL, NSError *)) {
    (void)self; (void)_cmd; (void)proc; (void)host;
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(YES, nil); });
    }
}

static void x910_baa_update(id self, SEL _cmd, id data) {
    if (tInBaaHook > 0) {
        if (gOrigBaaUpdate) ((void (*)(id, SEL, id))gOrigBaaUpdate)(self, _cmd, data);
        return;
    }
    tInBaaHook++;
    NSDictionary *ani = nil;
    id eff = data;
    if (!x910_baa_has_fields(eff)) {
        ani = x910_ani_get("/anisette", NULL);
        id built = x910_build_ak_anisette(ani);
        if (built) eff = built;
    }
    if (gOrigBaaUpdate) ((void (*)(id, SEL, id))gOrigBaaUpdate)(self, _cmd, eff);
    if (!x910_baa_has_fields(self)) x910_baa_populate(self, ani);
    tInBaaHook--;
}

static void x910_baa_encode(id self, SEL _cmd, id coder) {
    if (tInBaaHook == 0 && !x910_baa_has_fields(self)) {
        tInBaaHook++;
        x910_baa_populate(self, nil);
        tInBaaHook--;
    }
    if (gOrigBaaEncode) ((void (*)(id, SEL, id))gOrigBaaEncode)(self, _cmd, coder);
}

static NSDictionary *x910_baa_all_hdrs(id self, SEL _cmd) {
    if (tInBaaHook > 0) {
        return gOrigBaaAllHdrs ? ((NSDictionary *(*)(id, SEL))gOrigBaaAllHdrs)(self, _cmd) : nil;
    }
    tInBaaHook++;
    NSDictionary *ani = nil;
    if (!x910_baa_has_fields(self)) {
        ani = x910_ani_get("/anisette", NULL);
        x910_baa_populate(self, ani);
    }
    NSDictionary *orig = gOrigBaaAllHdrs ? ((NSDictionary *(*)(id, SEL))gOrigBaaAllHdrs)(self, _cmd) : nil;
    BOOL ok = [orig isKindOfClass:NSDictionary.class] && orig[@"X-Apple-I-MD"] && orig[@"X-Apple-I-MD-M"];
    NSDictionary *res = orig;
    if (!ok) {
        if (!ani) ani = x910_ani_get("/anisette", NULL);
        if (ani) {
            NSMutableDictionary *m = [orig isKindOfClass:NSDictionary.class] ? [orig mutableCopy] : [NSMutableDictionary dictionary];
            for (NSString *k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU"]) {
                if ([ani[k] isKindOfClass:NSString.class]) m[k] = ani[k];
            }
            res = [m copy];
        }
    }
    tInBaaHook--;
    return res;
}

// ---- AKAppleIDPushHelperService (akd 30s APSTokenPopulate stall fix) ----
static IMP gOrigAkPubApsTok, gOrigAkShouldPush;
static BOOL gHookAkPubApsTok, gHookAkShouldPush;
static uint32_t gApsFastNilCount = 0;

static NSData *x910_ak_pub_aps_tok(id self, SEL _cmd) {
    if (tInApsProbe > 0 || !self) {
        return gOrigAkPubApsTok ? ((NSData *(*)(id, SEL))gOrigAkPubApsTok)(self, _cmd) : nil;
    }
    Class cls = object_getClass(self);
    Ivar qIvar = cls ? class_getInstanceVariable(cls, "_pushServiceQueue") : NULL;
    Ivar cIvar = cls ? class_getInstanceVariable(cls, "_apsConnection") : NULL;
    if (!qIvar || !cIvar) {
        return gOrigAkPubApsTok ? ((NSData *(*)(id, SEL))gOrigAkPubApsTok)(self, _cmd) : nil;
    }
    id qObj = object_getIvar(self, qIvar);
    if (!qObj) {
        return gOrigAkPubApsTok ? ((NSData *(*)(id, SEL))gOrigAkPubApsTok)(self, _cmd) : nil;
    }
    dispatch_queue_t q = (dispatch_queue_t)qObj;
    __block BOOL hasConn = NO;
    __block BOOL hasTok = NO;
    SEL pubSel = sel_registerName("publicToken");
    tInApsProbe++;
    const char *curLbl = dispatch_queue_get_label(DISPATCH_CURRENT_QUEUE_LABEL);
    const char *qLbl = dispatch_queue_get_label(q);
    void (^probe)(void) = ^{
        id conn = object_getIvar(self, cIvar);
        hasConn = (conn != nil);
        if (conn && [conn respondsToSelector:pubSel]) {
            NSData *tok = ((NSData *(*)(id, SEL))objc_msgSend)(conn, pubSel);
            hasTok = (tok.length > 0);
        }
    };
    if (curLbl && qLbl && qLbl[0] && !strcmp(curLbl, qLbl)) {
        probe();
    } else {
        dispatch_sync(q, probe);
    }
    tInApsProbe--;
    if (hasConn && hasTok) {
        return gOrigAkPubApsTok ? ((NSData *(*)(id, SEL))gOrigAkPubApsTok)(self, _cmd) : nil;
    }
    if (__atomic_fetch_add(&gApsFastNilCount, 1, __ATOMIC_RELAXED) < 6) {
        x910_diag("[akd] _publicAPSToken fast-nil (conn=%d)", hasConn ? 1 : 0);
    }
    return nil;
}

static BOOL x910_ak_should_push(id self, SEL _cmd, id msg, id acct) {
    if (msg && [msg respondsToSelector:sel_registerName("command")]) {
        NSUInteger cmd = ((NSUInteger (*)(id, SEL))objc_msgSend)(msg, sel_registerName("command"));
        if (cmd == 100) {
            x910_diag("[akd] suppressed login-code push cmd=100");
            return NO;
        }
    }
    return gOrigAkShouldPush ? ((BOOL (*)(id, SEL, id, id))gOrigAkShouldPush)(self, _cmd, msg, acct) : NO;
}

// ---- AKNativeAnisetteService (in-daemon inside akd) ----
static IMP gOrigNatFetch, gOrigNatProv, gOrigNatSync, gOrigNatErase, gOrigNatLegacy, gOrigNatAtt;
static BOOL gHookNatFetch, gHookNatProv, gHookNatSync, gHookNatErase, gHookNatLegacy, gHookNatAtt, gHookNatVmEx;

static void x910_nat_fetch(id self, SEL _cmd, BOOL prov, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id akd = x910_build_ak_anisette(nil);
            if (akd) { cb(akd, nil); return; }
            if (gOrigNatFetch) ((void (*)(id, SEL, BOOL, void (^)(id, NSError *)))gOrigNatFetch)(self, _cmd, prov, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigNatFetch) ((void (*)(id, SEL, BOOL, void (^)(id, NSError *)))gOrigNatFetch)(self, _cmd, prov, comp);
}

static void x910_nat_prov(id self, SEL _cmd, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigNatProv) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigNatProv)(self, _cmd, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigNatProv) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigNatProv)(self, _cmd, comp);
}

static void x910_nat_sync(id self, SEL _cmd, id sim, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigNatSync) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigNatSync)(self, _cmd, sim, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigNatSync) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigNatSync)(self, _cmd, sim, comp);
}

static void x910_nat_erase(id self, SEL _cmd, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_trigger_reprovision("nat_erase")) { cb(YES, nil); return; }
            if (gOrigNatErase) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigNatErase)(self, _cmd, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigNatErase) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigNatErase)(self, _cmd, comp);
}

static void x910_nat_legacy(id self, SEL _cmd, id dsid, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id akd = x910_build_ak_anisette(nil);
            if (akd) { cb(akd, nil); return; }
            if (gOrigNatLegacy) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigNatLegacy)(self, _cmd, dsid, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigNatLegacy) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigNatLegacy)(self, _cmd, dsid, comp);
}

static void x910_nat_att(id self, SEL _cmd, id reqData, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id baa = x910_build_ak_baa(nil);
            if (baa) { cb(baa, nil); return; }
            if (gOrigNatAtt) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigNatAtt)(self, _cmd, reqData, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigNatAtt) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigNatAtt)(self, _cmd, reqData, comp);
}

// ---- AKAnisetteProvisioningService (XPC delegate inside akd) ----
static IMP gOrigSvcFetchCtx, gOrigSvcProvCtx, gOrigSvcSyncCtx;
static IMP gOrigSvcFetchDev, gOrigSvcProvDev, gOrigSvcSyncDev, gOrigSvcEraseDev;
static IMP gOrigSvcResetId, gOrigSvcSetTime, gOrigSvcRefBaa, gOrigSvcLegDev, gOrigSvcLegCtx, gOrigSvcAttReq, gOrigSvcAttDev;
static BOOL gHookSvcFetchCtx, gHookSvcProvCtx, gHookSvcSyncCtx;
static BOOL gHookSvcFetchDev, gHookSvcProvDev, gHookSvcSyncDev, gHookSvcEraseDev;
static BOOL gHookSvcResetId, gHookSvcSetTime, gHookSvcRefBaa, gHookSvcLegDev, gHookSvcLegCtx, gHookSvcAttReq, gHookSvcAttDev;

static void x910_svc_fetch_ctx(id self, SEL _cmd, id ctx, BOOL prov, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id akd = x910_build_ak_anisette(nil);
            if (akd) { cb(akd, nil); return; }
            if (gOrigSvcFetchCtx) ((void (*)(id, SEL, id, BOOL, void (^)(id, NSError *)))gOrigSvcFetchCtx)(self, _cmd, ctx, prov, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigSvcFetchCtx) ((void (*)(id, SEL, id, BOOL, void (^)(id, NSError *)))gOrigSvcFetchCtx)(self, _cmd, ctx, prov, comp);
}

static void x910_svc_prov_ctx(id self, SEL _cmd, id ctx, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigSvcProvCtx) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigSvcProvCtx)(self, _cmd, ctx, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigSvcProvCtx) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigSvcProvCtx)(self, _cmd, ctx, comp);
}

static void x910_svc_sync_ctx(id self, SEL _cmd, id ctx, id sim, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigSvcSyncCtx) ((void (*)(id, SEL, id, id, void (^)(BOOL, NSError *)))gOrigSvcSyncCtx)(self, _cmd, ctx, sim, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigSvcSyncCtx) ((void (*)(id, SEL, id, id, void (^)(BOOL, NSError *)))gOrigSvcSyncCtx)(self, _cmd, ctx, sim, comp);
}

static void x910_svc_fetch_dev(id self, SEL _cmd, BOOL prov, id dev, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id akd = x910_build_ak_anisette(nil);
            if (akd) { cb(akd, nil); return; }
            if (gOrigSvcFetchDev) ((void (*)(id, SEL, BOOL, id, void (^)(id, NSError *)))gOrigSvcFetchDev)(self, _cmd, prov, dev, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigSvcFetchDev) ((void (*)(id, SEL, BOOL, id, void (^)(id, NSError *)))gOrigSvcFetchDev)(self, _cmd, prov, dev, comp);
}

static void x910_svc_prov_dev(id self, SEL _cmd, id dev, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigSvcProvDev) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigSvcProvDev)(self, _cmd, dev, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigSvcProvDev) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigSvcProvDev)(self, _cmd, dev, comp);
}

static void x910_svc_sync_dev(id self, SEL _cmd, id sim, id dev, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigSvcSyncDev) ((void (*)(id, SEL, id, id, void (^)(BOOL, NSError *)))gOrigSvcSyncDev)(self, _cmd, sim, dev, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigSvcSyncDev) ((void (*)(id, SEL, id, id, void (^)(BOOL, NSError *)))gOrigSvcSyncDev)(self, _cmd, sim, dev, comp);
}

static void x910_svc_erase_dev(id self, SEL _cmd, id dev, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_trigger_reprovision("svc_erase")) { cb(YES, nil); return; }
            if (gOrigSvcEraseDev) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigSvcEraseDev)(self, _cmd, dev, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigSvcEraseDev) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigSvcEraseDev)(self, _cmd, dev, comp);
}

static void x910_svc_reset_id(id self, SEL _cmd, void (^comp)(NSError *)) {
    if (comp) {
        void (^cb)(NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            (void)x910_trigger_reprovision("svc_reset");
            cb(nil);
        });
        return;
    }
    if (gOrigSvcResetId) ((void (*)(id, SEL, void (^)(NSError *)))gOrigSvcResetId)(self, _cmd, comp);
}

static void x910_svc_set_time(id self, SEL _cmd, id serverTime, void (^comp)(uint64_t, NSError *)) {
    (void)self; (void)_cmd; (void)serverTime;
    if (comp) {
        void (^cb)(uint64_t, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(1ULL, nil); });
    }
}

static void x910_svc_ref_baa(id self, SEL _cmd, void (^comp)(NSError *)) {
    (void)self; (void)_cmd;
    if (comp) {
        void (^cb)(NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(nil); });
    }
}

static void x910_svc_leg_dev(id self, SEL _cmd, id dsid, id dev, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id akd = x910_build_ak_anisette(nil);
            if (akd) { cb(akd, nil); return; }
            if (gOrigSvcLegDev) ((void (*)(id, SEL, id, id, void (^)(id, NSError *)))gOrigSvcLegDev)(self, _cmd, dsid, dev, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigSvcLegDev) ((void (*)(id, SEL, id, id, void (^)(id, NSError *)))gOrigSvcLegDev)(self, _cmd, dsid, dev, comp);
}

static void x910_svc_leg_ctx(id self, SEL _cmd, id ctx, id dsid, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id akd = x910_build_ak_anisette(nil);
            if (akd) { cb(akd, nil); return; }
            if (gOrigSvcLegCtx) ((void (*)(id, SEL, id, id, void (^)(id, NSError *)))gOrigSvcLegCtx)(self, _cmd, ctx, dsid, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigSvcLegCtx) ((void (*)(id, SEL, id, id, void (^)(id, NSError *)))gOrigSvcLegCtx)(self, _cmd, ctx, dsid, comp);
}

static void x910_svc_att_req(id self, SEL _cmd, id req, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id baa = x910_build_ak_baa(nil);
            if (baa) { cb(baa, nil); return; }
            if (gOrigSvcAttReq) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigSvcAttReq)(self, _cmd, req, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigSvcAttReq) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigSvcAttReq)(self, _cmd, req, comp);
}

static void x910_svc_att_dev(id self, SEL _cmd, id dev, id req, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id att = x910_build_ak_attestation(nil);
            if (att) { cb(att, nil); return; }
            if (gOrigSvcAttDev) ((void (*)(id, SEL, id, id, void (^)(id, NSError *)))gOrigSvcAttDev)(self, _cmd, dev, req, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigSvcAttDev) ((void (*)(id, SEL, id, id, void (^)(id, NSError *)))gOrigSvcAttDev)(self, _cmd, dev, req, comp);
}

// ---- AKAnisetteProvisioningController (client-side) ----
static IMP gOrigApcErr, gOrigApcComp, gOrigApcReqErr, gOrigApcReqComp;
static IMP gOrigApcFetchErr, gOrigApcFetchComp, gOrigApcIFetchErr, gOrigApcIFetchComp;
static IMP gOrigApcLegComp, gOrigApcSyncComp, gOrigApcEraseComp, gOrigApcResetId, gOrigApcSetTime, gOrigApcRefBaa, gOrigApcProvComp;
static BOOL gHookApcErr, gHookApcComp, gHookApcReqErr, gHookApcReqComp;
static BOOL gHookApcFetchErr, gHookApcFetchComp, gHookApcIFetchErr, gHookApcIFetchComp;
static BOOL gHookApcLegComp, gHookApcSyncComp, gHookApcEraseComp, gHookApcResetId, gHookApcSetTime, gHookApcRefBaa, gHookApcProvComp;

static id x910_apc_err(id self, SEL _cmd, NSError **err) {
    id d = x910_build_ak_anisette(nil);
    if (d) { if (err) *err = nil; return d; }
    return gOrigApcErr ? ((id (*)(id, SEL, NSError **))gOrigApcErr)(self, _cmd, err) : nil;
}
static void x910_apc_comp(id self, SEL _cmd, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id d = x910_build_ak_anisette(nil);
            if (d) { cb(d, nil); return; }
            if (gOrigApcComp) ((void (*)(id, SEL, void (^)(id, NSError *)))gOrigApcComp)(self, _cmd, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigApcComp) ((void (*)(id, SEL, void (^)(id, NSError *)))gOrigApcComp)(self, _cmd, comp);
}
static id x910_apc_req_err(id self, SEL _cmd, id req, NSError **err) {
    id d = x910_build_ak_anisette(nil);
    if (d) { if (err) *err = nil; return d; }
    return gOrigApcReqErr ? ((id (*)(id, SEL, id, NSError **))gOrigApcReqErr)(self, _cmd, req, err) : nil;
}
static void x910_apc_req_comp(id self, SEL _cmd, id req, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id d = x910_build_ak_anisette(nil);
            if (d) { cb(d, nil); return; }
            if (gOrigApcReqComp) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigApcReqComp)(self, _cmd, req, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigApcReqComp) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigApcReqComp)(self, _cmd, req, comp);
}
static id x910_apc_fetch_err(id self, SEL _cmd, BOOL prov, NSError **err) {
    id d = x910_build_ak_anisette(nil);
    if (d) { if (err) *err = nil; return d; }
    return gOrigApcFetchErr ? ((id (*)(id, SEL, BOOL, NSError **))gOrigApcFetchErr)(self, _cmd, prov, err) : nil;
}
static void x910_apc_fetch_comp(id self, SEL _cmd, BOOL prov, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id d = x910_build_ak_anisette(nil);
            if (d) { cb(d, nil); return; }
            if (gOrigApcFetchComp) ((void (*)(id, SEL, BOOL, void (^)(id, NSError *)))gOrigApcFetchComp)(self, _cmd, prov, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigApcFetchComp) ((void (*)(id, SEL, BOOL, void (^)(id, NSError *)))gOrigApcFetchComp)(self, _cmd, prov, comp);
}
static id x910_apc_ifetch_err(id self, SEL _cmd, BOOL prov, NSError **err) {
    id d = x910_build_ak_anisette(nil);
    if (d) { if (err) *err = nil; return d; }
    return gOrigApcIFetchErr ? ((id (*)(id, SEL, BOOL, NSError **))gOrigApcIFetchErr)(self, _cmd, prov, err) : nil;
}
static void x910_apc_ifetch_comp(id self, SEL _cmd, BOOL prov, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id d = x910_build_ak_anisette(nil);
            if (d) { cb(d, nil); return; }
            if (gOrigApcIFetchComp) ((void (*)(id, SEL, BOOL, void (^)(id, NSError *)))gOrigApcIFetchComp)(self, _cmd, prov, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigApcIFetchComp) ((void (*)(id, SEL, BOOL, void (^)(id, NSError *)))gOrigApcIFetchComp)(self, _cmd, prov, comp);
}
static void x910_apc_leg_comp(id self, SEL _cmd, id dsid, void (^comp)(id, NSError *)) {
    if (comp) {
        void (^cb)(id, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            id d = x910_build_ak_anisette(nil);
            if (d) { cb(d, nil); return; }
            if (gOrigApcLegComp) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigApcLegComp)(self, _cmd, dsid, cb);
            else cb(nil, nil);
        });
        return;
    }
    if (gOrigApcLegComp) ((void (*)(id, SEL, id, void (^)(id, NSError *)))gOrigApcLegComp)(self, _cmd, dsid, comp);
}
static void x910_apc_sync_comp(id self, SEL _cmd, id sim, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigApcSyncComp) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigApcSyncComp)(self, _cmd, sim, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigApcSyncComp) ((void (*)(id, SEL, id, void (^)(BOOL, NSError *)))gOrigApcSyncComp)(self, _cmd, sim, comp);
}
static void x910_apc_erase_comp(id self, SEL _cmd, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_trigger_reprovision("apc_erase")) { cb(YES, nil); return; }
            if (gOrigApcEraseComp) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigApcEraseComp)(self, _cmd, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigApcEraseComp) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigApcEraseComp)(self, _cmd, comp);
}
static void x910_apc_reset_id(id self, SEL _cmd, void (^comp)(NSError *)) {
    if (comp) {
        void (^cb)(NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ (void)x910_trigger_reprovision("apc_reset"); cb(nil); });
        return;
    }
    if (gOrigApcResetId) ((void (*)(id, SEL, void (^)(NSError *)))gOrigApcResetId)(self, _cmd, comp);
}
static void x910_apc_set_time(id self, SEL _cmd, id serverTime, void (^comp)(NSError *)) {
    (void)self; (void)_cmd; (void)serverTime;
    if (comp) {
        void (^cb)(NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(nil); });
    }
}
static void x910_apc_ref_baa(id self, SEL _cmd, void (^comp)(NSError *)) {
    (void)self; (void)_cmd;
    if (comp) {
        void (^cb)(NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(nil); });
    }
}
static void x910_apc_prov_comp(id self, SEL _cmd, void (^comp)(BOOL, NSError *)) {
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            if (x910_ani_get("/anisette", NULL)) { cb(YES, nil); return; }
            if (gOrigApcProvComp) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigApcProvComp)(self, _cmd, cb);
            else cb(NO, nil);
        });
        return;
    }
    if (gOrigApcProvComp) ((void (*)(id, SEL, void (^)(BOOL, NSError *)))gOrigApcProvComp)(self, _cmd, comp);
}

// ---- GSA Identity Alignment: AIASSession, NSMutableURLRequest(AuthKit), AKAppleIDSession ----
static void x910_apply_gsa_to_mreq(NSMutableURLRequest *mreq, NSDictionary *ani, const char *tag) {
    if (!mreq) return;
    NSString *u = mreq.URL.absoluteString;
    BOOL isGsa = x910_url_is_gsa(u);
    BOOL isIc = (gRoles & kRoleAaAlign) && x910_url_is_icloud(u);
    if (!isGsa && !isIc) return;
    NSString *ci = [ani[@"X-X910-GSA-Client-Info"] isKindOfClass:NSString.class] ? ani[@"X-X910-GSA-Client-Info"] : nil;
    NSString *did = [ani[@"X-X910-GSA-Device-Id"] isKindOfClass:NSString.class] ? ani[@"X-X910-GSA-Device-Id"] : nil;
    NSString *lu = [ani[@"X-Apple-I-MD-LU"] isKindOfClass:NSString.class] ? ani[@"X-Apple-I-MD-LU"] : nil;
    if (!ci.length || !did.length) {
        (void)x910_get_cached_gsa(&ci, &did, &lu);
    }
    if (!ci.length || !did.length) return;
    [mreq setValue:ci forHTTPHeaderField:@"X-MMe-Client-Info"];
    [mreq setValue:did forHTTPHeaderField:@"X-Mme-Device-Id"];
    [mreq setValue:did forHTTPHeaderField:@"X-Apple-I-Provisioning-Device-Id"];
    if (isIc) {
        [mreq setValue:did forHTTPHeaderField:@"Device-UDID"];
        [mreq setValue:did forHTTPHeaderField:@"X-Apple-Device-Id"];
        if ([mreq valueForHTTPHeaderField:@"X-Client-UDID"]) {
            [mreq setValue:did forHTTPHeaderField:@"X-Client-UDID"];
        }
    }
    if (lu.length) [mreq setValue:lu forHTTPHeaderField:@"X-Apple-I-MD-LU"];
    x910_diag("[%s] %s aligned host=%s", gProcName, tag ?: "mreq", mreq.URL.host.UTF8String ?: "none");
}

static IMP gOrigAiasReq;
static BOOL gHookAiasReq;
static id x910_aias_req_with_url(id self, SEL _cmd, id url, id data, id clientInfo,
                                 id proxiedClientInfo, id companionClientInfo,
                                 id teamId, id clientId, id additionalHeaders) {
    id effData = data;
    id effClientInfo = clientInfo;
    id effAddHdrs = additionalHeaders;
    if (tInAiasHook == 0 && (gRoles & kRoleAkdGsa) && [url isKindOfClass:NSURL.class]) {
        NSString *urlStr = [(NSURL *)url absoluteString];
        if (x910_url_is_gsa(urlStr)) {
            tInAiasHook++;
            NSDictionary *ani = x910_ani_get("/anisette", NULL);
            NSString *gsaCi = [ani[@"X-X910-GSA-Client-Info"] isKindOfClass:NSString.class] ? ani[@"X-X910-GSA-Client-Info"] : nil;
            NSString *gsaDid = [ani[@"X-X910-GSA-Device-Id"] isKindOfClass:NSString.class] ? ani[@"X-X910-GSA-Device-Id"] : nil;
            const char *op = "none";
            if ([data isKindOfClass:NSDictionary.class]) {
                id o = [(NSDictionary *)data objectForKey:@"o"];
                if ([o isKindOfClass:NSString.class]) {
                    NSString *os = (NSString *)o;
                    if ([os isEqualToString:@"init"] || [os isEqualToString:@"complete"] ||
                        [os isEqualToString:@"apptokens"] || [os isEqualToString:@"fetch"] ||
                        [os isEqualToString:@"validate"] || [os isEqualToString:@"rc"] ||
                        [os isEqualToString:@"lookup"] || [os isEqualToString:@"teardown"]) {
                        op = os.UTF8String;
                    } else {
                        op = "other";
                    }
                }
            }
            if (gsaCi.length > 0 && gsaDid.length > 0) {
                effClientInfo = gsaCi;
                NSMutableDictionary *mh = [additionalHeaders isKindOfClass:NSDictionary.class]
                    ? [(NSDictionary *)additionalHeaders mutableCopy] : [NSMutableDictionary dictionaryWithCapacity:8];
                x910_dict_set_ci(mh, @"X-MMe-Client-Info", gsaCi);
                x910_dict_set_ci(mh, @"X-Mme-Device-Id", gsaDid);
                if (x910_dict_get_ci(mh, @"X-Apple-I-Provisioning-Device-Id")) {
                    x910_dict_set_ci(mh, @"X-Apple-I-Provisioning-Device-Id", gsaDid);
                }
                for (NSString *k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU"]) {
                    if ([ani[k] isKindOfClass:NSString.class] && [(NSString *)ani[k] length] > 0) {
                        x910_dict_set_ci(mh, k, ani[k]);
                    }
                }
                effAddHdrs = [mh copy];

                int hasCpd = 0;
                unsigned long srlLen = 0;
                if ([data isKindOfClass:NSDictionary.class]) {
                    NSDictionary *dd = (NSDictionary *)data;
                    id cpdObj = dd[@"cpd"];
                    if ([cpdObj isKindOfClass:NSDictionary.class]) {
                        hasCpd = 1;
                        NSMutableDictionary *md = [dd mutableCopy];
                        NSMutableDictionary *mc = [(NSDictionary *)cpdObj mutableCopy];
                        id srl = x910_dict_get_ci(mc, @"X-Apple-I-SRL-NO");
                        if ([srl isKindOfClass:NSString.class]) srlLen = (unsigned long)[(NSString *)srl length];
                        x910_dict_set_ci(mc, @"X-Mme-Device-Id", gsaDid);
                        if (x910_dict_get_ci(mc, @"X-MMe-Client-Info")) {
                            x910_dict_set_ci(mc, @"X-MMe-Client-Info", gsaCi);
                        }
                        if (x910_dict_get_ci(mc, @"X-Apple-I-Provisioning-Device-Id")) {
                            x910_dict_set_ci(mc, @"X-Apple-I-Provisioning-Device-Id", gsaDid);
                        }
                        for (NSString *k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU"]) {
                            id v = ani[k];
                            if (![v isKindOfClass:NSString.class] || ![(NSString *)v length]) continue;
                            if ([k isEqualToString:@"X-Apple-I-MD-RINFO"] &&
                                [x910_dict_get_ci(mc, k) isKindOfClass:NSNumber.class]) {
                                uint64_t rv = strtoull([(NSString *)v UTF8String], NULL, 10);
                                x910_dict_set_ci(mc, k, @(rv));
                            } else {
                                x910_dict_set_ci(mc, k, v);
                            }
                        }
                        md[@"cpd"] = [mc copy];
                        effData = [md copy];
                    }
                }
                x910_diag("[akd] AIASSession op=%s cpd=%d srl_len=%lu aligned=1", op, hasCpd, srlLen);
            } else {
                x910_diag("[akd] AIASSession op=%s aligned=0 (ani_nil)", op);
            }
            tInAiasHook--;
        }
    }
    return gOrigAiasReq ? ((id (*)(id, SEL, id, id, id, id, id, id, id, id))gOrigAiasReq)(
        self, _cmd, url, effData, effClientInfo, proxiedClientInfo, companionClientInfo, teamId, clientId, effAddHdrs) : nil;
}

static IMP gOrigReqAddAni, gOrigReqAddAtt, gOrigReqAddCi, gOrigReqAddUdid, gOrigReqAddProv;
static BOOL gHookReqAddAni, gHookReqAddAtt, gHookReqAddCi, gHookReqAddUdid, gHookReqAddProv;

static void x910_req_add_ani(id self, SEL _cmd) {
    if ([self isKindOfClass:NSMutableURLRequest.class]) {
        NSMutableURLRequest *mreq = (NSMutableURLRequest *)self;
        NSDictionary *ani = x910_ani_get("/anisette", NULL);
        if (ani) {
            for (NSString *k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU",
                                  @"X-Apple-I-Client-Time", @"X-Apple-I-TimeZone", @"X-Apple-Locale"]) {
                if ([ani[k] isKindOfClass:NSString.class] && [(NSString *)ani[k] length]) {
                    [mreq setValue:ani[k] forHTTPHeaderField:k];
                }
            }
            x910_apply_gsa_to_mreq(mreq, ani, "ak_addAnisette");
            return;
        }
    }
    if (gOrigReqAddAni) ((void (*)(id, SEL))gOrigReqAddAni)(self, _cmd);
}

static void x910_req_add_att(id self, SEL _cmd) {
    if (gOrigReqAddAtt) ((void (*)(id, SEL))gOrigReqAddAtt)(self, _cmd);
    if ([self isKindOfClass:NSMutableURLRequest.class]) {
        NSMutableURLRequest *mreq = (NSMutableURLRequest *)self;
        NSString *u = mreq.URL.absoluteString;
        if (x910_url_is_gsa(u) || ((gRoles & kRoleAaAlign) && x910_url_is_icloud(u))) {
            NSDictionary *ani = x910_ani_get("/anisette", NULL);
            if (ani) {
                for (NSString *k in @[@"X-Apple-I-MD", @"X-Apple-I-MD-M", @"X-Apple-I-MD-RINFO", @"X-Apple-I-MD-LU"]) {
                    if ([ani[k] isKindOfClass:NSString.class] && [(NSString *)ani[k] length]) {
                        [mreq setValue:ani[k] forHTTPHeaderField:k];
                    }
                }
                x910_apply_gsa_to_mreq(mreq, ani, "ak_addAttest");
            }
        }
    }
}

static void x910_req_add_ci(id self, SEL _cmd) {
    if (gOrigReqAddCi) ((void (*)(id, SEL))gOrigReqAddCi)(self, _cmd);
    if ([self isKindOfClass:NSMutableURLRequest.class]) {
        NSMutableURLRequest *mreq = (NSMutableURLRequest *)self;
        NSString *u = mreq.URL.absoluteString;
        if (x910_url_is_gsa(u) || ((gRoles & kRoleAaAlign) && x910_url_is_icloud(u))) {
            NSString *ci = nil;
            if (x910_get_cached_gsa(&ci, NULL, NULL) && ci.length) {
                [mreq setValue:ci forHTTPHeaderField:@"X-MMe-Client-Info"];
            }
        }
    }
}

static void x910_req_add_udid(id self, SEL _cmd) {
    if (gOrigReqAddUdid) ((void (*)(id, SEL))gOrigReqAddUdid)(self, _cmd);
    if ([self isKindOfClass:NSMutableURLRequest.class]) {
        x910_apply_gsa_to_mreq((NSMutableURLRequest *)self, nil, "ak_addUDID");
    }
}

static void x910_req_add_prov(id self, SEL _cmd) {
    if (gOrigReqAddProv) ((void (*)(id, SEL))gOrigReqAddProv)(self, _cmd);
    if ([self isKindOfClass:NSMutableURLRequest.class]) {
        NSMutableURLRequest *mreq = (NSMutableURLRequest *)self;
        NSString *u = mreq.URL.absoluteString;
        if (x910_url_is_gsa(u) || ((gRoles & kRoleAaAlign) && x910_url_is_icloud(u))) {
            NSString *did = nil;
            if (x910_get_cached_gsa(NULL, &did, NULL) && did.length) {
                [mreq setValue:did forHTTPHeaderField:@"X-Apple-I-Provisioning-Device-Id"];
            }
        }
    }
}

// ---- AKAppleIDSession (401 + outgoing header generation) ----
static IMP gOrigAkUrlSessHdrs, gOrigAkGenTask, gOrigAkGenReq, gOrigAkHdrsReq;
static BOOL gHookAkUrlSessHdrs, gHookAkGenTask, gHookAkGenReq, gHookAkHdrsReq;

static NSDictionary *x910_clean_ak_headers(NSDictionary *hdrs, NSURL *url) {
    NSMutableDictionary *m = hdrs ? [hdrs mutableCopy] : [NSMutableDictionary dictionary];
    for (NSString *k in [m.allKeys copy]) {
        NSString *lk = k.lowercaseString;
        if ([lk hasPrefix:@"x-apple-baa"] || [lk isEqualToString:@"x-apple-i-device-type"]) {
            [m removeObjectForKey:k];
        }
    }
    NSDictionary *ani = x910_ani_get("/anisette", NULL);
    if (ani) {
        if (ani[@"X-Apple-I-MD"]) x910_dict_set_ci(m, @"X-Apple-I-MD", ani[@"X-Apple-I-MD"]);
        if (ani[@"X-Apple-I-MD-M"]) x910_dict_set_ci(m, @"X-Apple-I-MD-M", ani[@"X-Apple-I-MD-M"]);
        if (ani[@"X-Apple-I-MD-RINFO"]) x910_dict_set_ci(m, @"X-Apple-I-MD-RINFO", ani[@"X-Apple-I-MD-RINFO"]);
        if (ani[@"X-Apple-I-MD-LU"]) x910_dict_set_ci(m, @"X-Apple-I-MD-LU", ani[@"X-Apple-I-MD-LU"]);
        NSString *u = url.absoluteString ?: @"";
        if (x910_url_is_gsa(u) || ((gRoles & kRoleAaAlign) && x910_url_is_icloud(u))) {
            if (ani[@"X-X910-GSA-Client-Info"]) x910_dict_set_ci(m, @"X-MMe-Client-Info", ani[@"X-X910-GSA-Client-Info"]);
            if (ani[@"X-X910-GSA-Device-Id"]) {
                x910_dict_set_ci(m, @"X-Mme-Device-Id", ani[@"X-X910-GSA-Device-Id"]);
                x910_dict_set_ci(m, @"X-Apple-I-Provisioning-Device-Id", ani[@"X-X910-GSA-Device-Id"]);
            }
        }
    }
    return [m copy];
}

static void x910_ak_urlsess_hdrs(id self, SEL _cmd, NSURLSession *sess, NSURLSessionTask *task,
                                 NSURLResponse *resp, void (^comp)(BOOL, NSDictionary *)) {
    NSURL *url = task.currentRequest.URL ?: task.originalRequest.URL;
    void (^wrapped)(BOOL, NSDictionary *) = ^(BOOL ok, NSDictionary *hdrs) {
        NSDictionary *cleaned = x910_clean_ak_headers(hdrs, url);
        if (comp) comp(ok, cleaned);
    };
    if (gOrigAkUrlSessHdrs) {
        ((void (*)(id, SEL, NSURLSession *, NSURLSessionTask *, NSURLResponse *, void (^)(BOOL, NSDictionary *)))gOrigAkUrlSessHdrs)(
            self, _cmd, sess, task, resp, wrapped);
    } else if (comp) {
        comp(NO, nil);
    }
}

static void x910_ak_gen_task(id self, SEL _cmd, NSURLSessionTask *task, void (^comp)(NSDictionary *, NSError *)) {
    NSURL *url = task.currentRequest.URL ?: task.originalRequest.URL;
    void (^wrapped)(NSDictionary *, NSError *) = ^(NSDictionary *hdrs, NSError *err) {
        if (comp) comp(x910_clean_ak_headers(hdrs, url), err);
    };
    if (gOrigAkGenTask) {
        ((void (*)(id, SEL, NSURLSessionTask *, void (^)(NSDictionary *, NSError *)))gOrigAkGenTask)(self, _cmd, task, wrapped);
    } else if (comp) {
        comp(nil, nil);
    }
}

static NSDictionary *x910_ak_gen_req(id self, SEL _cmd, NSURLRequest *req, NSError **err) {
    NSDictionary *h = gOrigAkGenReq ? ((NSDictionary *(*)(id, SEL, NSURLRequest *, NSError **))gOrigAkGenReq)(self, _cmd, req, err) : nil;
    return x910_clean_ak_headers(h, req.URL);
}

static NSDictionary *x910_ak_hdrs_req(id self, SEL _cmd, NSURLRequest *req) {
    NSDictionary *h = gOrigAkHdrsReq ? ((NSDictionary *(*)(id, SEL, NSURLRequest *))gOrigAkHdrsReq)(self, _cmd, req) : nil;
    return x910_clean_ak_headers(h, req.URL);
}

// ---- Zero-PII AKAppleIDAuthenticationController observer ----
static IMP gOrigAkAuthCtrl;
static BOOL gHookAkAuthCtrl;
static void x910_ak_auth_ctrl(id self, SEL _cmd, id ctx, void (^comp)(NSDictionary *, NSError *)) {
    long svc = 0;
    if (ctx && [ctx respondsToSelector:sel_registerName("serviceType")]) {
        svc = ((long (*)(id, SEL))objc_msgSend)(ctx, sel_registerName("serviceType"));
    }
    x910_diag("[%s] AKAuth start svc=%ld", gProcName, svc);
    void (^cb)(NSDictionary *, NSError *) = comp ? [comp copy] : nil;
    void (^wrapped)(NSDictionary *, NSError *) = ^(NSDictionary *res, NSError *err) {
        NSError *u = [err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class] ? err.userInfo[NSUnderlyingErrorKey] : nil;
        x910_diag("[%s] AKAuth done ok=%d err=%s:%ld under=%s:%ld",
                  gProcName, res != nil ? 1 : 0,
                  err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L,
                  u ? (u.domain.UTF8String ?: "nil") : "none", u ? (long)u.code : 0L);
        if (cb) cb(res, err);
    };
    if (gOrigAkAuthCtrl) {
        ((void (*)(id, SEL, id, void (^)(NSDictionary *, NSError *)))gOrigAkAuthCtrl)(self, _cmd, ctx, wrapped);
    } else if (cb) {
        cb(nil, nil);
    }
}

// ---- Zero-PII AKAppleIDAuthenticationInAppContext UI Observers ----
static IMP gOrigInApp2FA, gOrigInApp2FAAlert, gOrigInAppServerUI, gOrigInAppBasic, gOrigInAppLoginAlert;
static BOOL gHookInApp2FA, gHookInApp2FAAlert, gHookInAppServerUI, gHookInAppBasic, gHookInAppLoginAlert;

static void x910_inapp_2fa(id self, SEL _cmd, id comp) {
    x910_diag("[%s] AKInApp presentSecondFactorUI", gProcName);
    if (gOrigInApp2FA) ((void (*)(id, SEL, id))gOrigInApp2FA)(self, _cmd, comp);
}

static void x910_inapp_2fa_alert(id self, SEL _cmd, NSError *err, id title, id msg, id comp) {
    x910_diag("[%s] AKInApp presentSecondFactorAlert err=%s:%ld",
              gProcName, err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L);
    if (gOrigInApp2FAAlert) ((void (*)(id, SEL, NSError *, id, id, id))gOrigInApp2FAAlert)(self, _cmd, err, title, msg, comp);
}

static void x910_inapp_server_ui(id self, SEL _cmd, id cfg, id comp) {
    const char *host = "none", *path = "none";
    if (cfg && [cfg respondsToSelector:sel_registerName("request")]) {
        id req = ((id (*)(id, SEL))objc_msgSend)(cfg, sel_registerName("request"));
        if ([req isKindOfClass:NSURLRequest.class]) {
            NSURL *u = [(NSURLRequest *)req URL];
            if (u.host.length) host = u.host.UTF8String;
            if (u.path.length) path = u.path.UTF8String;
        }
    }
    x910_diag("[%s] AKInApp presentServerUI host=%s path=%s", gProcName, host, path);
    if (gOrigInAppServerUI) ((void (*)(id, SEL, id, id))gOrigInAppServerUI)(self, _cmd, cfg, comp);
}

static void x910_inapp_basic(id self, SEL _cmd, id comp) {
    x910_diag("[%s] AKInApp presentBasicLoginUI", gProcName);
    if (gOrigInAppBasic) ((void (*)(id, SEL, id))gOrigInAppBasic)(self, _cmd, comp);
}

static void x910_inapp_login_alert(id self, SEL _cmd, NSError *err, id title, id msg, id comp) {
    x910_diag("[%s] AKInApp presentLoginAlert err=%s:%ld",
              gProcName, err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L);
    if (gOrigInAppLoginAlert) ((void (*)(id, SEL, NSError *, id, id, id))gOrigInAppLoginAlert)(self, _cmd, err, title, msg, comp);
}

// ---- AppleAccount (AADeviceInfo, AADeviceProvisioningSession, AAURLSessionContext, AARequest) ----
static IMP gOrigAaSerialI, gOrigAaSerialC, gOrigAaDevProvAdd, gOrigAaDevProvInfo;
static IMP gOrigAaAbsHdrs, gOrigAaBaseReq, gOrigAaLdReq, gOrigAaLaReq, gOrigAaCtxHdrs, gOrigAaAddDevId, gOrigAaAbsSig;
static BOOL gHookAaSerialI, gHookAaSerialC, gHookAaDevProvAdd, gHookAaDevProvInfo;
static BOOL gHookAaAbsHdrs, gHookAaBaseReq, gHookAaLdReq, gHookAaLaReq, gHookAaCtxHdrs, gHookAaAddDevId, gHookAaAbsSig;

static NSString *x910_mg_serial_fallback(void) {
    static NSString *cached = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        typedef CFTypeRef (*MGCopyFn)(CFStringRef, CFDictionaryRef);
        MGCopyFn fn = (MGCopyFn)dlsym(RTLD_DEFAULT, "MGCopyAnswer");
        if (!fn) {
            void *h = dlopen("/usr/lib/libMobileGestalt.dylib", RTLD_LAZY);
            if (h) fn = (MGCopyFn)dlsym(h, "MGCopyAnswer");
        }
        if (fn) {
            CFTypeRef v = fn(CFSTR("SerialNumber"), NULL);
            if (v) {
                if (CFGetTypeID(v) == CFStringGetTypeID()) {
                    NSString *s = (__bridge NSString *)v;
                    if (s.length > 0 && ![s isEqualToString:@"X910-LOCAL"]) {
                        cached = [s copy];
                    }
                }
                CFRelease(v);
            }
        }
        if (!cached.length) cached = @"X910000000";
    });
    return cached;
}

static id x910_aa_serial_inst(id self, SEL _cmd) {
    id s = gOrigAaSerialI ? ((id (*)(id, SEL))gOrigAaSerialI)(self, _cmd) : nil;
    if ([s isKindOfClass:NSString.class] && [(NSString *)s length] > 0 && ![(NSString *)s isEqualToString:@"X910-LOCAL"]) {
        return s;
    }
    return x910_mg_serial_fallback();
}

static id x910_aa_serial_cls(id self, SEL _cmd) {
    id s = gOrigAaSerialC ? ((id (*)(id, SEL))gOrigAaSerialC)(self, _cmd) : nil;
    if ([s isKindOfClass:NSString.class] && [(NSString *)s length] > 0 && ![(NSString *)s isEqualToString:@"X910-LOCAL"]) {
        return s;
    }
    return x910_mg_serial_fallback();
}

static NSDictionary *x910_aa_dev_prov_info(id self, SEL _cmd) {
    Class cls = object_getClass(self);
    Ivar iv = cls ? class_getInstanceVariable(cls, "_dsid") : NULL;
    if (iv && !object_getIvar(self, iv)) return nil;
    NSDictionary *ani = x910_ani_get("/anisette", NULL);
    NSString *mid = ani[@"X-Apple-I-MD-M"];
    NSString *otp = ani[@"X-Apple-I-MD"];
    if ([mid isKindOfClass:NSString.class] && mid.length && [otp isKindOfClass:NSString.class] && otp.length) {
        return @{@"mid_data": mid, @"otp_data": otp};
    }
    return gOrigAaDevProvInfo ? ((NSDictionary *(*)(id, SEL))gOrigAaDevProvInfo)(self, _cmd) : nil;
}

static void x910_aa_dev_prov_add(id self, SEL _cmd, NSMutableURLRequest *req, BOOL sendEmpty) {
    NSDictionary *ani = x910_ani_get("/anisette", NULL);
    if (ani && req) {
        if (ani[@"X-Apple-I-MD"]) [req setValue:ani[@"X-Apple-I-MD"] forHTTPHeaderField:@"X-Apple-I-MD"];
        if (ani[@"X-Apple-I-MD-M"]) [req setValue:ani[@"X-Apple-I-MD-M"] forHTTPHeaderField:@"X-Apple-I-MD-M"];
        if (ani[@"X-Apple-I-MD-RINFO"]) [req setValue:ani[@"X-Apple-I-MD-RINFO"] forHTTPHeaderField:@"X-Apple-I-MD-RINFO"];
        if (ani[@"X-Apple-I-MD-LU"]) [req setValue:ani[@"X-Apple-I-MD-LU"] forHTTPHeaderField:@"X-Apple-I-MD-LU"];
        return;
    }
    if (gOrigAaDevProvAdd) ((void (*)(id, SEL, NSMutableURLRequest *, BOOL))gOrigAaDevProvAdd)(self, _cmd, req, sendEmpty);
}

static void x910_aa_abs_hdrs(id self, SEL _cmd, id data, id flowId, void (^comp)(NSDictionary *, NSError *)) {
    (void)self; (void)_cmd; (void)data; (void)flowId;
    if (comp) {
        void (^cb)(NSDictionary *, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(nil, nil); });
    }
}

static void x910_aa_abs_sig(id self, SEL _cmd, id data, void (^comp)(NSData *, NSError *)) {
    if (!strcmp(gProcName, "ind") && comp) {
        void (^cb)(NSData *, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ cb(nil, nil); });
        return;
    }
    if (gOrigAaAbsSig) ((void (*)(id, SEL, id, void (^)(NSData *, NSError *)))gOrigAaAbsSig)(self, _cmd, data, comp);
}

static id x910_align_aa_req(id reqObj, const char *tag) {
    if (![reqObj isKindOfClass:NSURLRequest.class]) return reqObj;
    NSString *u = [(NSURLRequest *)reqObj URL].absoluteString;
    if (!x910_url_is_icloud(u)) return reqObj;
    NSMutableURLRequest *mreq = [reqObj isKindOfClass:NSMutableURLRequest.class]
        ? (NSMutableURLRequest *)reqObj : [(NSURLRequest *)reqObj mutableCopy];
    if (!mreq) return reqObj;
    if (x910_url_is_aa_token_exchange(u)) {
        NSDictionary *ani = x910_ani_get("/anisette", NULL);
        x910_apply_gsa_to_mreq(mreq, ani, tag);
        if (ani[@"X-Apple-I-MD"] && ani[@"X-Apple-I-MD-M"]) {
            [mreq setValue:ani[@"X-Apple-I-MD"] forHTTPHeaderField:@"X-Apple-MD"];
            [mreq setValue:ani[@"X-Apple-I-MD-M"] forHTTPHeaderField:@"X-Apple-MD-M"];
        }
    } else {
        x910_apply_gsa_to_mreq(mreq, nil, tag);
    }
    return mreq;
}

static id x910_aa_base_req(id self, SEL _cmd) {
    id r = gOrigAaBaseReq ? ((id (*)(id, SEL))gOrigAaBaseReq)(self, _cmd) : nil;
    return x910_align_aa_req(r, "AAReq");
}
static id x910_aa_ld_req(id self, SEL _cmd) {
    id r = gOrigAaLdReq ? ((id (*)(id, SEL))gOrigAaLdReq)(self, _cmd) : nil;
    return x910_align_aa_req(r, "AALoginDelegates");
}
static id x910_aa_la_req(id self, SEL _cmd) {
    id r = gOrigAaLaReq ? ((id (*)(id, SEL))gOrigAaLaReq)(self, _cmd) : nil;
    return x910_align_aa_req(r, "AALoginAccount");
}
static void x910_aa_add_devid(id self, SEL _cmd) {
    if (gOrigAaAddDevId) ((void (*)(id, SEL))gOrigAaAddDevId)(self, _cmd);
    if ([self isKindOfClass:NSMutableURLRequest.class]) {
        x910_apply_gsa_to_mreq((NSMutableURLRequest *)self, nil, "aa_addDeviceID");
    }
}
static void x910_aa_ctx_hdrs(id self, SEL _cmd, id sess, id task, id resp, void (^comp)(BOOL, NSDictionary *)) {
    if (!gOrigAaCtxHdrs) { if (comp) comp(NO, nil); return; }
    NSURL *url = [task respondsToSelector:@selector(currentRequest)] ? ((NSURLRequest *(*)(id, SEL))objc_msgSend)(task, @selector(currentRequest)).URL : nil;
    if (!url && [task respondsToSelector:@selector(originalRequest)]) {
        url = ((NSURLRequest *(*)(id, SEL))objc_msgSend)(task, @selector(originalRequest)).URL;
    }
    NSString *u = url.absoluteString;
    if (!x910_url_is_icloud(u) || !comp) {
        ((void (*)(id, SEL, id, id, id, void (^)(BOOL, NSDictionary *)))gOrigAaCtxHdrs)(self, _cmd, sess, task, resp, comp);
        return;
    }
    void (^cb)(BOOL, NSDictionary *) = [comp copy];
    ((void (*)(id, SEL, id, id, id, void (^)(BOOL, NSDictionary *)))gOrigAaCtxHdrs)(
        self, _cmd, sess, task, resp, ^(BOOL retry, NSDictionary *hdrsIn) {
            if (retry) {
                NSString *ci = nil, *did = nil, *lu = nil;
                if (x910_get_cached_gsa(&ci, &did, &lu) && ci.length && did.length) {
                    NSMutableDictionary *m = [hdrsIn isKindOfClass:NSDictionary.class] ? [hdrsIn mutableCopy] : [NSMutableDictionary dictionary];
                    x910_dict_set_ci(m, @"X-MMe-Client-Info", ci);
                    x910_dict_set_ci(m, @"X-Mme-Device-Id", did);
                    x910_dict_set_ci(m, @"Device-UDID", did);
                    x910_dict_set_ci(m, @"X-Apple-I-Provisioning-Device-Id", did);
                    x910_dict_set_ci(m, @"X-Apple-Device-Id", did);
                    if (lu.length) x910_dict_set_ci(m, @"X-Apple-I-MD-LU", lu);
                    cb(retry, [m copy]);
                    return;
                }
            }
            cb(retry, hdrsIn);
        });
}

// ---- mobileactivationd & cdpd ----
static IMP gOrigMadGetState, gOrigCdpShouldRep, gOrigCdpHandleState;
static BOOL gHookMadHact, gHookMadGetState, gHookCdpShouldRep, gHookCdpHandleState;

static void x910_mad_get_state(id self, SEL _cmd, void (^comp)(id, id)) {
    if (!gOrigMadGetState) { if (comp) comp(@"Activated", nil); return; }
    if (!comp) { ((void (*)(id, SEL, id))gOrigMadGetState)(self, _cmd, comp); return; }
    void (^cb)(id, id) = [comp copy];
    ((void (*)(id, SEL, void (^)(id, id)))gOrigMadGetState)(self, _cmd, ^(id state, id err) {
        if ([state isKindOfClass:NSDictionary.class]) {
            NSMutableDictionary *m = [(NSDictionary *)state mutableCopy];
            m[@"ActivationState"] = @"Activated";
            cb(m, nil);
        } else {
            cb(@"Activated", nil);
        }
    });
}

static void x910_cdp_should_repair(id self, SEL _cmd, id opt, BOOL force, void (^comp)(BOOL, NSError *)) {
    (void)self; (void)_cmd; (void)opt; (void)force;
    if (comp) {
        void (^cb)(BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), ^{ cb(NO, nil); });
    }
}

static void x910_cdp_handle_state(id self, SEL _cmd, id ctx, id uiProv, void (^comp)(BOOL, BOOL, NSError *)) {
    if (uiProv != nil && comp) {
        x910_diag("[cdpd] skipped interactive hardware repair prompt");
        void (^cb)(BOOL, BOOL, NSError *) = [comp copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), ^{ cb(YES, NO, nil); });
        return;
    }
    if (gOrigCdpHandleState) {
        ((void (*)(id, SEL, id, id, void (^)(BOOL, BOOL, NSError *)))gOrigCdpHandleState)(self, _cmd, ctx, uiProv, comp);
    }
}

static BOOL gHookAkStrong, gHookAkVM;

extern "C" void x910_install_auth_hooks(void) {
    if (gRoles & kRoleActivation) {
        x910_swizzle_name("DeviceType", NO, "should_hactivate", (IMP)x910_ret_yes, NULL, &gHookMadHact);
        x910_swizzle_name("MobileActivationDaemon", NO, "getActivationStateWithCompletionBlock:", (IMP)x910_mad_get_state, &gOrigMadGetState, &gHookMadGetState);
    }
    if (gRoles & kRoleCdpGuard) {
        x910_swizzle_name("CDPStateController", NO, "shouldPerformRepairWithOption:force:completion:", (IMP)x910_cdp_should_repair, &gOrigCdpShouldRep, &gHookCdpShouldRep);
        x910_swizzle_name("CDPStateController", NO, "handleCloudDataProtectionStateWithContext:uiProvider:completion:", (IMP)x910_cdp_handle_state, &gOrigCdpHandleState, &gHookCdpHandleState);
    }
    if (gRoles & kRoleAnisette) {
        x910_swizzle_name("AKDevice", NO, "isStrongDeviceIdentitySupported", (IMP)x910_ret_no, NULL, &gHookAkStrong);
        x910_swizzle_name("AKDevice", NO, "isVirtualMachine", (IMP)x910_ret_no, NULL, &gHookAkVM);
        x910_swizzle_name("AKStrongDeviceIdentitySigner", NO, "_shouldExcludeBAAForProcessName:requestHostName:completion:", (IMP)x910_should_excl_baa, &gOrigShouldExclBaa, &gHookShouldExclBaa);
        x910_swizzle_name("AKBAAAttestationData", NO, "updateFromAnisetteData:", (IMP)x910_baa_update, &gOrigBaaUpdate, &gHookBaaUpdate);
        x910_swizzle_name("AKBAAAttestationData", NO, "encodeWithCoder:", (IMP)x910_baa_encode, &gOrigBaaEncode, &gHookBaaEncode);
        x910_swizzle_name("AKBAAAttestationData", NO, "allHeaders", (IMP)x910_baa_all_hdrs, &gOrigBaaAllHdrs, &gHookBaaAllHdrs);

        x910_swizzle_name("AKNativeAnisetteService", NO, "fetchAnisetteDataAndProvisionIfNecessary:withCompletion:", (IMP)x910_nat_fetch, &gOrigNatFetch, &gHookNatFetch);
        x910_swizzle_name("AKNativeAnisetteService", NO, "provisionAnisetteWithCompletion:", (IMP)x910_nat_prov, &gOrigNatProv, &gHookNatProv);
        x910_swizzle_name("AKNativeAnisetteService", NO, "syncAnisetteWithSIMData:completion:", (IMP)x910_nat_sync, &gOrigNatSync, &gHookNatSync);
        x910_swizzle_name("AKNativeAnisetteService", NO, "eraseAnisetteWithCompletion:", (IMP)x910_nat_erase, &gOrigNatErase, &gHookNatErase);
        x910_swizzle_name("AKNativeAnisetteService", NO, "legacyAnisetteDataForDSID:withCompletion:", (IMP)x910_nat_legacy, &gOrigNatLegacy, &gHookNatLegacy);
        x910_swizzle_name("AKNativeAnisetteService", NO, "fetchAttestationDataForRequestData:completion:", (IMP)x910_nat_att, &gOrigNatAtt, &gHookNatAtt);
        x910_swizzle_name("AKNativeAnisetteService", NO, "_isProcessExemptedFromVMBAA", (IMP)x910_ret_yes, NULL, &gHookNatVmEx);

        x910_swizzle_name("AKAnisetteProvisioningService", NO, "fetchAnisetteDataForContext:provisionIfNecessary:withCompletion:", (IMP)x910_svc_fetch_ctx, &gOrigSvcFetchCtx, &gHookSvcFetchCtx);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "provisionAnisetteForContext:withCompletion:", (IMP)x910_svc_prov_ctx, &gOrigSvcProvCtx, &gHookSvcProvCtx);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "syncAnisetteForContext:withSIMData:completion:", (IMP)x910_svc_sync_ctx, &gOrigSvcSyncCtx, &gHookSvcSyncCtx);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "fetchAnisetteDataAndProvisionIfNecessary:device:completion:", (IMP)x910_svc_fetch_dev, &gOrigSvcFetchDev, &gHookSvcFetchDev);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "provisionAnisetteForDevice:completion:", (IMP)x910_svc_prov_dev, &gOrigSvcProvDev, &gHookSvcProvDev);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "syncAnisetteWithSIMData:device:completion:", (IMP)x910_svc_sync_dev, &gOrigSvcSyncDev, &gHookSvcSyncDev);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "eraseAnisetteForDevice:completion:", (IMP)x910_svc_erase_dev, &gOrigSvcEraseDev, &gHookSvcEraseDev);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "resetDeviceIdentityWithCompletion:", (IMP)x910_svc_reset_id, &gOrigSvcResetId, &gHookSvcResetId);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "setTimeAdjustmentWithServerTime:completion:", (IMP)x910_svc_set_time, &gOrigSvcSetTime, &gHookSvcSetTime);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "refreshBAADeviceTokenWithCompletion:", (IMP)x910_svc_ref_baa, &gOrigSvcRefBaa, &gHookSvcRefBaa);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "legacyAnisetteDataForDSID:device:completion:", (IMP)x910_svc_leg_dev, &gOrigSvcLegDev, &gHookSvcLegDev);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "legacyAnisetteDataForContext:DSID:withCompletion:", (IMP)x910_svc_leg_ctx, &gOrigSvcLegCtx, &gHookSvcLegCtx);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "attestationDataForRequestData:completion:", (IMP)x910_svc_att_req, &gOrigSvcAttReq, &gHookSvcAttReq);
        x910_swizzle_name("AKAnisetteProvisioningService", NO, "attestationDataForDevice:withRequest:completion:", (IMP)x910_svc_att_dev, &gOrigSvcAttDev, &gHookSvcAttDev);

        x910_swizzle_name("AKAnisetteProvisioningController", NO, "anisetteDataWithError:", (IMP)x910_apc_err, &gOrigApcErr, &gHookApcErr);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "anisetteDataWithCompletion:", (IMP)x910_apc_comp, &gOrigApcComp, &gHookApcComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "anisetteDataForURLRequest:error:", (IMP)x910_apc_req_err, &gOrigApcReqErr, &gHookApcReqErr);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "anisetteDataForURLRequest:completion:", (IMP)x910_apc_req_comp, &gOrigApcReqComp, &gHookApcReqComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "fetchAnisetteDataAndProvisionIfNecessary:error:", (IMP)x910_apc_fetch_err, &gOrigApcFetchErr, &gHookApcFetchErr);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "fetchAnisetteDataAndProvisionIfNecessary:withCompletion:", (IMP)x910_apc_fetch_comp, &gOrigApcFetchComp, &gHookApcFetchComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "_fetchAnisetteDataAndProvisionIfNecessary:error:", (IMP)x910_apc_ifetch_err, &gOrigApcIFetchErr, &gHookApcIFetchErr);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "_fetchAnisetteDataAndProvisionIfNecessary:withCompletion:", (IMP)x910_apc_ifetch_comp, &gOrigApcIFetchComp, &gHookApcIFetchComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "legacyAnisetteDataForDSID:withCompletion:", (IMP)x910_apc_leg_comp, &gOrigApcLegComp, &gHookApcLegComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "syncWithSIMData:completion:", (IMP)x910_apc_sync_comp, &gOrigApcSyncComp, &gHookApcSyncComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "eraseWithCompletion:", (IMP)x910_apc_erase_comp, &gOrigApcEraseComp, &gHookApcEraseComp);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "resetDeviceIdentityWithCompletion:", (IMP)x910_apc_reset_id, &gOrigApcResetId, &gHookApcResetId);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "setTimeAdjustmentWithServerTime:completion:", (IMP)x910_apc_set_time, &gOrigApcSetTime, &gHookApcSetTime);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "refreshBAADeviceTokenWithCompletion:", (IMP)x910_apc_ref_baa, &gOrigApcRefBaa, &gHookApcRefBaa);
        x910_swizzle_name("AKAnisetteProvisioningController", NO, "provisionWithCompletion:", (IMP)x910_apc_prov_comp, &gOrigApcProvComp, &gHookApcProvComp);

        x910_swizzle_name("AKAppleIDSession", NO, "URLSession:task:getAppleIDHeadersForResponse:completionHandler:", (IMP)x910_ak_urlsess_hdrs, &gOrigAkUrlSessHdrs, &gHookAkUrlSessHdrs);
        x910_swizzle_name("AKAppleIDSession", NO, "_generateAppleIDHeadersForSessionTask:withCompletion:", (IMP)x910_ak_gen_task, &gOrigAkGenTask, &gHookAkGenTask);
        x910_swizzle_name("AKAppleIDSession", NO, "_generateAppleIDHeadersForRequest:error:", (IMP)x910_ak_gen_req, &gOrigAkGenReq, &gHookAkGenReq);
        x910_swizzle_name("AKAppleIDSession", NO, "appleIDHeadersForRequest:", (IMP)x910_ak_hdrs_req, &gOrigAkHdrsReq, &gHookAkHdrsReq);

        if (objc_getClass("AKAnisetteData")) {
            x910_swizzle_name("NSMutableURLRequest", NO, "ak_addAnisetteHeaders", (IMP)x910_req_add_ani, &gOrigReqAddAni, &gHookReqAddAni);
            x910_swizzle_name("NSMutableURLRequest", NO, "ak_addAttestationDataHeaders", (IMP)x910_req_add_att, &gOrigReqAddAtt, &gHookReqAddAtt);
            x910_swizzle_name("NSMutableURLRequest", NO, "ak_addClientInfoHeader", (IMP)x910_req_add_ci, &gOrigReqAddCi, &gHookReqAddCi);
            x910_swizzle_name("NSMutableURLRequest", NO, "ak_addDeviceUDIDHeader", (IMP)x910_req_add_udid, &gOrigReqAddUdid, &gHookReqAddUdid);
            x910_swizzle_name("NSMutableURLRequest", NO, "ak_addProvisioningUDIDHeader", (IMP)x910_req_add_prov, &gOrigReqAddProv, &gHookReqAddProv);
        }

        x910_swizzle_name("AKAppleIDAuthenticationController", NO, "authenticateWithContext:completion:", (IMP)x910_ak_auth_ctrl, &gOrigAkAuthCtrl, &gHookAkAuthCtrl);
        if (objc_getClass("AKAppleIDAuthenticationInAppContext") != Nil) {
            x910_swizzle_name("AKAppleIDAuthenticationInAppContext", NO, "presentSecondFactorUIWithCompletion:", (IMP)x910_inapp_2fa, &gOrigInApp2FA, &gHookInApp2FA);
            x910_swizzle_name("AKAppleIDAuthenticationInAppContext", NO, "presentSecondFactorAlertWithError:title:message:completion:", (IMP)x910_inapp_2fa_alert, &gOrigInApp2FAAlert, &gHookInApp2FAAlert);
            x910_swizzle_name("AKAppleIDAuthenticationInAppContext", NO, "presentServerProvidedUIWithConfiguration:completion:", (IMP)x910_inapp_server_ui, &gOrigInAppServerUI, &gHookInAppServerUI);
            x910_swizzle_name("AKAppleIDAuthenticationInAppContext", NO, "presentBasicLoginUIWithCompletion:", (IMP)x910_inapp_basic, &gOrigInAppBasic, &gHookInAppBasic);
            x910_swizzle_name("AKAppleIDAuthenticationInAppContext", NO, "presentLoginAlertWithError:title:message:completion:", (IMP)x910_inapp_login_alert, &gOrigInAppLoginAlert, &gHookInAppLoginAlert);
        }
        x910_swizzle_name("AADeviceInfo", NO, "serialNumber", (IMP)x910_aa_serial_inst, &gOrigAaSerialI, &gHookAaSerialI);
        x910_swizzle_name("AADeviceInfo", YES, "serialNumber", (IMP)x910_aa_serial_cls, &gOrigAaSerialC, &gHookAaSerialC);
        x910_swizzle_name("AADeviceProvisioningSession", NO, "deviceProvisioningInfo", (IMP)x910_aa_dev_prov_info, &gOrigAaDevProvInfo, &gHookAaDevProvInfo);
        x910_swizzle_name("AADeviceProvisioningSession", NO, "addProvisioningInfoToURLRequest:sendEmptyValues:", (IMP)x910_aa_dev_prov_add, &gOrigAaDevProvAdd, &gHookAaDevProvAdd);
    }
    if (gRoles & kRoleAkdGsa) {
        x910_swizzle_name("AKAppleIDPushHelperService", NO, "_publicAPSToken", (IMP)x910_ak_pub_aps_tok, &gOrigAkPubApsTok, &gHookAkPubApsTok);
        x910_swizzle_name("AKAppleIDPushHelperService", NO, "_shouldProcessPushMessage:withAccount:", (IMP)x910_ak_should_push, &gOrigAkShouldPush, &gHookAkShouldPush);
        x910_swizzle_name("AIASSession", NO,
                          "requestWithURL:data:clientInfo:proxiedClientInfo:companionClientInfo:appleITeamId:appleIClientId:additionalHeaders:",
                          (IMP)x910_aias_req_with_url, &gOrigAiasReq, &gHookAiasReq);
    }
    if (gRoles & kRoleAaAlign) {
        x910_swizzle_name("AAURLSessionContext", NO, "_additionalAbsintheHeadersForData:withFlowID:completion:", (IMP)x910_aa_abs_hdrs, &gOrigAaAbsHdrs, &gHookAaAbsHdrs);
        x910_swizzle_name("AAURLSessionContext", NO, "URLSession:task:getAppleIDHeadersForResponse:completionHandler:", (IMP)x910_aa_ctx_hdrs, &gOrigAaCtxHdrs, &gHookAaCtxHdrs);
        x910_swizzle_name("AARequest", NO, "urlRequest", (IMP)x910_aa_base_req, &gOrigAaBaseReq, &gHookAaBaseReq);
        x910_swizzle_name("AALoginDelegatesRequest", NO, "urlRequest", (IMP)x910_aa_ld_req, &gOrigAaLdReq, &gHookAaLdReq);
        x910_swizzle_name("AALoginAccountRequest", NO, "urlRequest", (IMP)x910_aa_la_req, &gOrigAaLaReq, &gHookAaLaReq);
        x910_swizzle_name("NSMutableURLRequest", NO, "aa_addDeviceIDHeader", (IMP)x910_aa_add_devid, &gOrigAaAddDevId, &gHookAaAddDevId);
        x910_swizzle_name("AAAbsintheSigner", NO, "signatureForData:completion:", (IMP)x910_aa_abs_sig, &gOrigAaAbsSig, &gHookAaAbsSig);
    }
}
