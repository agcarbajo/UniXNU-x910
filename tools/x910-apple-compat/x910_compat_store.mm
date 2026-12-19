// SPDX-License-Identifier: MIT
// AppleMediaServices (AMS) / Store / Music compatibility module for SM-X910 iPadOS 27.

#import "x910_compat_core.h"
#include <ctype.h>
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <zlib.h>

static const char *x910_block_sig(id handler) {
    if (!handler) return NULL;
    struct {
        void *isa;
        int flags, reserved;
        void *invoke;
        struct {
            unsigned long reserved, size;
            void *rest[3];
        } *descriptor;
    } *b = (__bridge decltype(b))handler;
    if (!b || !(b->flags & (1 << 30)) || !b->descriptor) return NULL;
    return (const char *)b->descriptor->rest[(b->flags & (1 << 25)) ? 2 : 0];
}

static NSString *const kDefaultStorefront = @"143454-8,29"; // Spain (ES), signed-out nil fallback only

static const char *const kAbsintheRequestsJson =
    "[{\"criteria\":{\"path\":\"/buyProduct\",\"buyParams\":{\"addFunds\":\"true\"},"
    "\"host\":\"buy.itunes.apple.com\"},\"body\":true},"
    "{\"headers\":[\"X-Apple-I-Client-Time\"],"
    "\"criteria\":{\"regex\":\"^https://.*-?buy[.]itunes[.]apple[.]com.*/offers/device($|[?].*)\"},\"body\":true},"
    "{\"criteria\":{\"regex\":\"^(http|https)://.*-?buy[.]itunes[.]apple[.]com/commerce/adoption/eligibility.*\"},\"body\":true},"
    "{\"criteria\":{\"regex\":\"^(http|https)://.*-?buy[.]itunes[.]apple[.]com/WebObjects/MZFinance[.]woa/wa"
    "((/com[.]apple[.]jingle[.]app[.]finance[.]DirectAction)?)/adopt.*\"},\"body\":false,\"params\":[\"udid\",\"serial-no\"]},"
    "{\"criteria\":{\"regex\":\"^(http|https)://play[.]itunes[.]apple[.]com/WebObjects/MZPlay[.]woa/wa/eligibility/deviceAccountCheck.*\"},\"body\":true},"
    "{\"criteria\":{\"regex\":\"^(http|https)://musicstatus[.]itunes[.]apple[.]com/v1/eligibility/deviceAccountCheck.*\"},\"body\":true},"
    "{\"criteria\":{\"regex\":\"^(http|https)://mzstorekit(-sb)?[.]itunes[.]apple[.]com/inApps/v1/refund.*\"},\"body\":false,\"params\":[\"guid\"]},"
    "{\"criteria\":{\"path\":\"/v1/owl/signToken\",\"host\":\"news-client.apple.com\",\"params\":[\"udid\",\"serial-no\"]},\"body\":true},"
    "{\"criteria\":{\"path\":\"/account/reengagement/token/evaluate\"},\"body\":true},"
    "{\"criteria\":{\"path\":\"/adAttribution/reengagement/token/evaluate\"},\"body\":true},"
    "{\"criteria\":{\"regex\":\"^(http|https)://amp-api[.]apps-marketplace[.]apple[.]com/report/2/xp_app_install\"},\"body\":true}]";

static BOOL x910_store_ret_no(id self, SEL _cmd) { (void)self; (void)_cmd; return NO; }
static id x910_store_ret_nil(id self, SEL _cmd) { (void)self; (void)_cmd; return nil; }
static NSInteger x910_store_rp_disabled(id self, SEL _cmd) { (void)self; (void)_cmd; return 2; }

// ---- Mescal SAP HTTP Request Signing + PAT Fast-Fail + Storefront Fallback ----
static IMP gOrigMescalPromise, gOrigMescalSessSign, gOrigMescalSessSignBag;
static IMP gOrigMescalFpInit, gOrigMescalFpComplete, gOrigMescalFpSign;
static IMP gOrigPatFetch, gOrigAmsStorefront, gOrigAmsStorefrontMedia;
static BOOL gHookMescalPromise, gHookMescalSessSign, gHookMescalSessSignBag;
static BOOL gHookMescalFpInit, gHookMescalFpComplete, gHookMescalFpSign;
static BOOL gHookPatFetch, gHookAmsStorefront, gHookAmsStorefrontMedia;
static IMP gOrigSsvSigErr, gOrigSsvISigErr, gOrigSsvSignComp, gOrigSsvPrimed;
static BOOL gHookSsvSigErr, gHookSsvISigErr, gHookSsvSignComp, gHookSsvPrimed;
static _Thread_local int tInSsvSap = 0;

static id x910_mescal_promise(id self, SEL _cmd, id data, NSInteger type, id bag) {
    NSData *sig = [data isKindOfClass:NSData.class] ? x910_sapd_sign((NSData *)data) : nil;
    Class promiseCls = objc_getClass("AMSPromise");
    if (sig.length > 0 && promiseCls) {
        id promise = ((id (*)(id, SEL, id))objc_msgSend)((id)promiseCls, sel_registerName("promiseWithResult:"), sig);
        if (promise) return promise;
    }
    return gOrigMescalPromise ? ((id (*)(id, SEL, id, NSInteger, id))gOrigMescalPromise)(self, _cmd, data, type, bag) : nil;
}

static id x910_mescal_sess_sign(id self, SEL _cmd, id data, id bag, NSError **err) {
    NSData *sig = [data isKindOfClass:NSData.class] ? x910_sapd_sign((NSData *)data) : nil;
    if (sig.length > 0) {
        if (err) *err = nil;
        return sig;
    }
    return gOrigMescalSessSign ? ((id (*)(id, SEL, id, id, NSError **))gOrigMescalSessSign)(self, _cmd, data, bag, err) : nil;
}

static id x910_mescal_sess_sign_bag(id self, SEL _cmd, id data, id bag) {
    NSData *sig = [data isKindOfClass:NSData.class] ? x910_sapd_sign((NSData *)data) : nil;
    Class promiseCls = objc_getClass("AMSPromise");
    if (sig.length > 0 && promiseCls) {
        id promise = ((id (*)(id, SEL, id))objc_msgSend)((id)promiseCls, sel_registerName("promiseWithResult:"), sig);
        if (promise) return promise;
    }
    return gOrigMescalSessSignBag ? ((id (*)(id, SEL, id, id))gOrigMescalSessSignBag)(self, _cmd, data, bag) : nil;
}

typedef id (*X910MescalFpInitFn)(__attribute__((ns_consumed)) id, SEL, NSInteger, id, NSError **)
    __attribute__((ns_returns_retained));
typedef id (*X910AllocFn)(id, SEL) __attribute__((ns_returns_retained));

static __attribute__((ns_returns_retained)) id x910_mescal_fp_init(__attribute__((ns_consumed)) id self, SEL _cmd, NSInteger type, id logKey, NSError **err) {
    NSError *e = nil;
    id res = gOrigMescalFpInit ? ((X910MescalFpInitFn)gOrigMescalFpInit)(self, _cmd, type, logKey, &e) : nil;
    if (res) {
        if (err) *err = e;
        return res;
    }
    if (err) *err = nil;
    Class cls = objc_getClass("AMSMescalFairPlay");
    return cls ? ((X910AllocFn)objc_msgSend)((id)cls, sel_registerName("alloc")) : nil;
}

static BOOL x910_mescal_fp_complete(id self, SEL _cmd) { (void)self; (void)_cmd; return YES; }

static id x910_mescal_fp_sign(id self, SEL _cmd, id data, NSError **err) {
    NSData *sig = [data isKindOfClass:NSData.class] ? x910_sapd_sign((NSData *)data) : nil;
    if (sig.length > 0) {
        if (err) *err = nil;
        return sig;
    }
    return gOrigMescalFpSign ? ((id (*)(id, SEL, id, NSError **))gOrigMescalFpSign)(self, _cmd, data, err) : nil;
}

static void x910_pat_fetch(id self, SEL _cmd, dispatch_queue_t queue, id handler) {
    if (!handler) {
        if (gOrigPatFetch) ((void (*)(id, SEL, dispatch_queue_t, id))gOrigPatFetch)(self, _cmd, queue, handler);
        return;
    }
    const char *sig = x910_block_sig(handler);
    if (!sig || strcmp(sig, "v24@?0@\"NSData\"8@\"NSError\"16") != 0) {
        if (gOrigPatFetch) ((void (*)(id, SEL, dispatch_queue_t, id))gOrigPatFetch)(self, _cmd, queue, handler);
        return;
    }
    void (^done)(NSData *, NSError *) = handler;
    NSError *err = [NSError errorWithDomain:@"NSPErrorDomain" code:1 userInfo:@{
        NSLocalizedDescriptionKey: @"Private Access Tokens are not available on this device"
    }];
    dispatch_async(queue ?: dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), ^{ done(nil, err); });
}

static id x910_ams_storefront(id self, SEL _cmd) {
    id sf = gOrigAmsStorefront ? ((id (*)(id, SEL))gOrigAmsStorefront)(self, _cmd) : nil;
    if ([sf isKindOfClass:NSString.class] && [(NSString *)sf length] > 0) return sf;
    return kDefaultStorefront;
}

static id x910_ams_storefront_media(id self, SEL _cmd, id mediaType) {
    id sf = gOrigAmsStorefrontMedia ? ((id (*)(id, SEL, id))gOrigAmsStorefrontMedia)(self, _cmd, mediaType) : nil;
    if ([sf isKindOfClass:NSString.class] && [(NSString *)sf length] > 0) return sf;
    return kDefaultStorefront;
}

static id x910_ssv_sig_err(id self, SEL _cmd, id data, NSError **err) {
    if (tInSsvSap == 0 && [data isKindOfClass:NSData.class]) {
        tInSsvSap++;
        NSData *sig = x910_sapd_sign((NSData *)data);
        tInSsvSap--;
        if (sig.length > 0) {
            if (err) *err = nil;
            return sig;
        }
    }
    return gOrigSsvSigErr ? ((id (*)(id, SEL, id, NSError **))gOrigSsvSigErr)(self, _cmd, data, err) : nil;
}

static id x910_ssv_isig_err(id self, SEL _cmd, id data, NSError **err) {
    if (tInSsvSap == 0 && [data isKindOfClass:NSData.class]) {
        tInSsvSap++;
        NSData *sig = x910_sapd_sign((NSData *)data);
        tInSsvSap--;
        if (sig.length > 0) {
            if (err) *err = nil;
            return sig;
        }
    }
    return gOrigSsvISigErr ? ((id (*)(id, SEL, id, NSError **))gOrigSsvISigErr)(self, _cmd, data, err) : nil;
}

static void x910_ssv_sign_comp(id self, SEL _cmd, id data, void (^completion)(NSData *, NSError *)) {
    if (completion && [data isKindOfClass:NSData.class]) {
        void (^cb)(NSData *, NSError *) = [completion copy];
        NSData *payload = [(NSData *)data copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            NSData *sig = x910_sapd_sign(payload);
            if (sig.length > 0) {
                cb(sig, nil);
                return;
            }
            if (gOrigSsvSignComp) {
                ((void (*)(id, SEL, id, void (^)(NSData *, NSError *)))gOrigSsvSignComp)(self, _cmd, payload, cb);
            } else {
                cb(nil, nil);
            }
        });
        return;
    }
    if (gOrigSsvSignComp) {
        ((void (*)(id, SEL, id, void (^)(NSData *, NSError *)))gOrigSsvSignComp)(self, _cmd, data, completion);
    }
}

static BOOL x910_ssv_primed(id self, SEL _cmd) {
    if (gOrigSsvPrimed && ((BOOL (*)(id, SEL))gOrigSsvPrimed)(self, _cmd)) return YES;
    return YES;
}

// ---- AMSAnisette + AMSAnisetteProvisionTask + AMSKeybag ----
static uint64_t x910_extract_acct_dsid(id acct) {
    if (!acct) return 0ULL;
    SEL s = sel_registerName("ams_DSID");
    if (![acct respondsToSelector:s]) return 0ULL;
    id d = ((id (*)(id, SEL))objc_msgSend)(acct, s);
    if ([d isKindOfClass:NSNumber.class]) return [(NSNumber *)d unsignedLongLongValue];
    if ([d isKindOfClass:NSString.class]) return strtoull([(NSString *)d UTF8String], NULL, 10);
    return 0ULL;
}

static uint64_t x910_extract_id_dsid(id accountID) {
    if ([accountID isKindOfClass:NSNumber.class]) return [(NSNumber *)accountID unsignedLongLongValue];
    if ([accountID isKindOfClass:NSString.class]) return strtoull([(NSString *)accountID UTF8String], NULL, 10);
    return 0ULL;
}

static IMP gOrigAmsAniHdrs, gOrigAmsAniErase, gOrigAmsAniSync, gOrigAmsProvStart, gOrigAmsProvFinish;
static BOOL gHookAmsAniHdrs, gHookAmsAniErase, gHookAmsAniSync, gHookAmsProvStart, gHookAmsProvFinish;
static int64_t gLastEraseSec[4] = {};

static bool x910_sanitize_hex_guid(const char *raw, char *out, size_t cap);
static bool x910_ic_device_guid_40hex(char *out, size_t cap);

static bool x910_url_has_40hex_guid(NSURL *u, char *out, size_t cap) {
    if (!u || !out || cap < 41) return false;
    NSURLComponents *comps = [NSURLComponents componentsWithURL:u resolvingAgainstBaseURL:NO];
    for (NSURLQueryItem *qi in comps.queryItems) {
        if ([qi.name.lowercaseString isEqualToString:@"guid"] && qi.value.length > 0) {
            char cand[48] = {};
            if (x910_sanitize_hex_guid(qi.value.UTF8String, cand, sizeof(cand)) && strlen(cand) == 40) {
                strlcpy(out, cand, cap);
                return true;
            }
        }
    }
    return false;
}

static bool x910_is_music_40hex_proc(void) {
    return (!strcmp(gProcName, "Music") || !strcmp(gProcName, "itunescloudd") ||
            !strcmp(gProcName, "mediaplaybackd") || !strcmp(gProcName, "musicd"));
}

static id x910_ams_ani_hdrs(id self, SEL _cmd, id req, id account, long type) {
    if (type == 2L) {
        char hwHex[48] = {};
        bool want40 = false;
        if ([req isKindOfClass:NSURLRequest.class] &&
            x910_url_has_40hex_guid([(NSURLRequest *)req URL], hwHex, sizeof(hwHex))) {
            want40 = true;
        } else if (x910_is_music_40hex_proc() && x910_ic_device_guid_40hex(hwHex, sizeof(hwHex))) {
            want40 = true;
        }
        NSDictionary *d = nil;
        if (want40) {
            char storePath[96];
            snprintf(storePath, sizeof(storePath), "/store?hw=%s", hwHex);
            d = x910_ani_get(storePath, NULL);
        }
        if (!d) {
            d = x910_ani_get("/store", NULL);
        }
        if (d && [d[@"X-Apple-AMD"] isKindOfClass:NSString.class] && [d[@"X-Apple-AMD-M"] isKindOfClass:NSString.class]) {
            return @{@"X-Apple-AMD": d[@"X-Apple-AMD"], @"X-Apple-AMD-M": d[@"X-Apple-AMD-M"]};
        }
    } else if (type == 1L) {
        uint64_t dsid = x910_extract_acct_dsid(account);
        if (dsid == 0ULL || dsid == UINT64_MAX || dsid == (UINT64_MAX - 1ULL)) return @{};
        char path[64];
        snprintf(path, sizeof(path), "/md?dsid=%llu", (unsigned long long)dsid);
        int st = 0;
        NSDictionary *d = x910_ani_get(path, &st);
        if (st == 200 && d && [d[@"X-Apple-MD"] isKindOfClass:NSString.class] && [d[@"X-Apple-MD-M"] isKindOfClass:NSString.class]) {
            return @{@"X-Apple-MD": d[@"X-Apple-MD"], @"X-Apple-MD-M": d[@"X-Apple-MD-M"]};
        }
        if (st == 404) return @{};
    }
    return gOrigAmsAniHdrs ? ((id (*)(id, SEL, id, id, long))gOrigAmsAniHdrs)(self, _cmd, req, account, type) : nil;
}

static BOOL x910_do_local_erase(long type, id account) {
    if (type != 1L && type != 2L) return NO;
    int64_t now = (int64_t)time(NULL);
    if (gLastEraseSec[type] > 0 && (now - gLastEraseSec[type]) < 15) return NO;
    gLastEraseSec[type] = now;
    char path[96];
    if (type == 2L) {
        char hwHex[48] = {};
        if (x910_is_music_40hex_proc() && x910_ic_device_guid_40hex(hwHex, sizeof(hwHex))) {
            snprintf(path, sizeof(path), "/store/erase?hw=%s", hwHex);
        } else {
            strlcpy(path, "/store/erase", sizeof(path));
        }
    } else {
        uint64_t dsid = x910_extract_acct_dsid(account);
        if (dsid == 0ULL) return NO;
        snprintf(path, sizeof(path), "/md/erase?dsid=%llu", (unsigned long long)dsid);
    }
    int st = 0;
    (void)x910_loopback_http(6969, "POST", path, NULL, nil, 10, &st);
    x910_diag("[%s] AMSAnisette erase type=%ld http=%d", gProcName, type, st);
    return st == 200;
}

static id x910_ams_ani_erase(id self, SEL _cmd, long type, id account) {
    if (type == 1L || type == 2L) {
        if (x910_do_local_erase(type, account)) {
            Class actCls = objc_getClass("AMSURLAction");
            if (actCls) {
                id retry = ((id (*)(id, SEL))objc_msgSend)((id)actCls, sel_registerName("retryAction"));
                if (retry) return retry;
            }
        }
        return nil;
    }
    return gOrigAmsAniErase ? ((id (*)(id, SEL, long, id))gOrigAmsAniErase)(self, _cmd, type, account) : nil;
}

static id x910_ams_ani_sync(id self, SEL _cmd, id actionData, long type, id account, id bag) {
    if (type == 1L || type == 2L) {
        if (x910_do_local_erase(type, account)) {
            Class actCls = objc_getClass("AMSURLAction");
            if (actCls) {
                id retry = ((id (*)(id, SEL))objc_msgSend)((id)actCls, sel_registerName("retryAction"));
                if (retry) return retry;
            }
        }
        return nil;
    }
    return gOrigAmsAniSync ? ((id (*)(id, SEL, id, long, id, id))gOrigAmsAniSync)(self, _cmd, actionData, type, account, bag) : nil;
}

static NSData *x910_ams_prov_start(id self, SEL _cmd, uint32_t *outSid, NSError **err) {
    long type = [self respondsToSelector:sel_registerName("type")] ? ((long (*)(id, SEL))objc_msgSend)(self, sel_registerName("type")) : 0L;
    id acct = [self respondsToSelector:sel_registerName("account")] ? ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("account")) : nil;
    id dataObj = [self respondsToSelector:sel_registerName("data")] ? ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("data")) : nil;
    NSData *spim = [dataObj isKindOfClass:NSData.class] ? (NSData *)dataObj : nil;
    uint64_t dsid = (type == 1L) ? x910_extract_acct_dsid(acct) : 0ULL;
    if (!spim.length || (type != 2L && (type != 1L || dsid == 0ULL))) {
        return gOrigAmsProvStart ? ((NSData *(*)(id, SEL, uint32_t *, NSError **))gOrigAmsProvStart)(self, _cmd, outSid, err) : nil;
    }
    char path[64];
    if (type == 2L) strlcpy(path, "/store/start", sizeof(path));
    else snprintf(path, sizeof(path), "/md/start?dsid=%llu", (unsigned long long)dsid);
    int st = 0;
    NSData *resp = x910_loopback_http(6969, "POST", path, "application/octet-stream", spim, 15, &st);
    if (st == 200 && resp.length) {
        id parsed = [NSJSONSerialization JSONObjectWithData:resp options:0 error:nil];
        if ([parsed isKindOfClass:NSDictionary.class]) {
            uint32_t sid = [parsed[@"session_id"] isKindOfClass:NSNumber.class] ? [parsed[@"session_id"] unsignedIntValue] : 0u;
            NSString *cpimB64 = [parsed[@"cpim"] isKindOfClass:NSString.class] ? parsed[@"cpim"] : nil;
            NSData *cpim = cpimB64 ? [[NSData alloc] initWithBase64EncodedString:cpimB64 options:NSDataBase64DecodingIgnoreUnknownCharacters] : nil;
            if (sid > 0 && cpim.length > 0) {
                if (outSid) *outSid = sid;
                if (err) *err = nil;
                x910_diag("[%s] AMSProv start OK type=%ld sid=%u", gProcName, type, sid);
                return cpim;
            }
        }
    }
    x910_diag("[%s] AMSProv start FAIL type=%ld http=%d", gProcName, type, st);
    if (err) *err = [NSError errorWithDomain:@"AMSErrorDomain" code:307 userInfo:@{NSLocalizedDescriptionKey: @"anisetted start failed"}];
    return nil;
}

static BOOL x910_ams_prov_finish(id self, SEL _cmd, id result, uint32_t sid, NSError **err) {
    long type = [self respondsToSelector:sel_registerName("type")] ? ((long (*)(id, SEL))objc_msgSend)(self, sel_registerName("type")) : 0L;
    id acct = [self respondsToSelector:sel_registerName("account")] ? ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("account")) : nil;
    uint64_t dsid = (type == 1L) ? x910_extract_acct_dsid(acct) : 0ULL;
    if (sid == 0u || (type != 2L && (type != 1L || dsid == 0ULL))) {
        return gOrigAmsProvFinish ? ((BOOL (*)(id, SEL, id, uint32_t, NSError **))gOrigAmsProvFinish)(self, _cmd, result, sid, err) : NO;
    }
    id obj = (result && [result respondsToSelector:sel_registerName("object")]) ? ((id (*)(id, SEL))objc_msgSend)(result, sel_registerName("object")) : nil;
    NSDictionary *dict = [obj isKindOfClass:NSDictionary.class] ? (NSDictionary *)obj : nil;
    id si = dict[@"settingInfo"];
    id tk = dict[@"transportKey"];
    NSString *siStr = [si isKindOfClass:NSString.class] ? (NSString *)si : ([si isKindOfClass:NSData.class] ? [(NSData *)si base64EncodedStringWithOptions:0] : nil);
    NSString *tkStr = [tk isKindOfClass:NSString.class] ? (NSString *)tk : ([tk isKindOfClass:NSData.class] ? [(NSData *)tk base64EncodedStringWithOptions:0] : nil);
    if (!siStr.length || !tkStr.length) {
        if (err) *err = [NSError errorWithDomain:@"AMSErrorDomain" code:307 userInfo:@{NSLocalizedDescriptionKey: @"missing settingInfo/transportKey"}];
        return NO;
    }
    NSData *body = [NSJSONSerialization dataWithJSONObject:@{@"settingInfo": siStr, @"transportKey": tkStr} options:0 error:nil];
    char path[96];
    if (type == 2L) snprintf(path, sizeof(path), "/store/finish?session_id=%u", sid);
    else snprintf(path, sizeof(path), "/md/finish?dsid=%llu&session_id=%u", (unsigned long long)dsid, sid);
    int st = 0;
    (void)x910_loopback_http(6969, "POST", path, "application/json", body, 15, &st);
    x910_diag("[%s] AMSProv finish type=%ld sid=%u http=%d", gProcName, type, sid, st);
    if (st == 200) {
        if (err) *err = nil;
        return YES;
    }
    if (err) *err = [NSError errorWithDomain:@"AMSErrorDomain" code:307 userInfo:@{NSLocalizedDescriptionKey: @"anisetted finish failed"}];
    return NO;
}

static IMP gOrigKbAcct, gOrigKbLeg, gOrigKbSwift, gOrigKbTypo, gOrigKbImp, gOrigKbImpLeg, gOrigKbImpDiv;
static BOOL gHookKbAcct, gHookKbLeg, gHookKbSwift, gHookKbTypo, gHookKbImp, gHookKbImpLeg, gHookKbImpDiv;
static IMP gOrigSsvGenBag, gOrigSsvImp1, gOrigSsvImp2;
static BOOL gHookSsvGenBag, gHookSsvImp1, gHookSsvImp2;
static IMP gOrigAmsAniAction, gOrigPurchEncode, gOrigAsdStartPurch, gOrigDevHwPlat, gOrigPurchProtoComp;
static BOOL gHookAmsAniAction, gHookPurchEncode, gHookAsdStartPurch, gHookDevHwPlat, gHookPurchProtoComp;
static volatile int gForceAnisetteKbsync = 1;
static volatile uint64_t gLastPurchaseDsid = 0;
static volatile uint64_t gLastMusicDsid = 0;
static volatile int gSubPlaybackMode = 0;

static uint64_t x910_resolve_active_store_dsid(id candidate) {
    uint64_t d = x910_extract_id_dsid(candidate);
    if (d != 0ULL) return d;
    d = x910_extract_acct_dsid(candidate);
    if (d != 0ULL) return d;
    d = __atomic_load_n(&gLastPurchaseDsid, __ATOMIC_ACQUIRE);
    if (d != 0ULL) return d;
    d = __atomic_load_n(&gLastMusicDsid, __ATOMIC_ACQUIRE);
    if (d != 0ULL) return d;
    Class storeCls = objc_getClass("ACAccountStore");
    if (storeCls && [(id)storeCls respondsToSelector:sel_registerName("ams_sharedAccountStore")]) {
        id st = ((id (*)(id, SEL))objc_msgSend)((id)storeCls, sel_registerName("ams_sharedAccountStore"));
        if (st && [st respondsToSelector:sel_registerName("ams_activeiTunesAccount")]) {
            id acct = ((id (*)(id, SEL))objc_msgSend)(st, sel_registerName("ams_activeiTunesAccount"));
            d = x910_extract_acct_dsid(acct);
            if (d != 0ULL) return d;
        }
    }
    return 0ULL;
}

static NSDictionary *x910_fetch_ani_kbsync_dict(uint64_t dsid) {
    if (dsid == 0ULL) return nil;
    char path[96];
    snprintf(path, sizeof(path), "/kbsync?dsid=%llu", (unsigned long long)dsid);
    return x910_ani_get(path, NULL);
}

static id x910_dev_hw_plat(id self, SEL _cmd) {
    (void)self;
    (void)_cmd;
    return @"t8142";
}

static bool x910_sanitize_hex_guid(const char *raw, char *out, size_t cap) {
    if (!raw || !out || cap < 41) return false;
    size_t n = 0;
    for (const char *p = raw; *p; ++p) {
        unsigned char c = (unsigned char)*p;
        if (isxdigit(c)) {
            if (n < 40) out[n++] = (char)toupper(c);
            else return false;
        }
    }
    out[n] = '\0';
    return (n == 40 || n == 12);
}

static bool x910_current_device_guid_hex(char *out, size_t cap) {
    static char sCachedGuid[48] = {};
    static bool sResolved = false;
    if (sResolved) {
        if (sCachedGuid[0] && cap > strlen(sCachedGuid)) {
            strlcpy(out, sCachedGuid, cap);
            return true;
        }
        return false;
    }
    char candidate[48] = {};
    Class devCls = objc_getClass("AMSDevice");
    SEL guidSel = sel_registerName("deviceGUID");
    if (devCls && [(id)devCls respondsToSelector:guidSel]) {
        id g = ((id (*)(id, SEL))objc_msgSend)((id)devCls, guidSel);
        if ([g isKindOfClass:NSString.class] && [(NSString *)g length] > 0) {
            if (x910_sanitize_hex_guid([(NSString *)g UTF8String], candidate, sizeof(candidate))) {
                strlcpy(sCachedGuid, candidate, sizeof(sCachedGuid));
                sResolved = true;
                strlcpy(out, sCachedGuid, cap);
                return true;
            }
        }
    }
    typedef CFTypeRef (*MgCopyFn)(CFStringRef);
    static MgCopyFn sMgCopy = NULL;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        void *h = dlopen("/usr/lib/libMobileGestalt.dylib", RTLD_LAZY | RTLD_LOCAL);
        if (h) sMgCopy = (MgCopyFn)dlsym(h, "MGCopyAnswer");
    });
    if (sMgCopy) {
        CFTypeRef v = sMgCopy(CFSTR("UniqueDeviceID"));
        if (v) {
            if (CFGetTypeID(v) == CFStringGetTypeID()) {
                NSString *ns = (__bridge NSString *)v;
                if (x910_sanitize_hex_guid(ns.UTF8String, candidate, sizeof(candidate))) {
                    strlcpy(sCachedGuid, candidate, sizeof(sCachedGuid));
                    sResolved = true;
                    CFRelease(v);
                    strlcpy(out, sCachedGuid, cap);
                    return true;
                }
            }
            CFRelease(v);
        }
    }
    return false;
}

static NSData *x910_fetch_kbsync_for_dsid(uint64_t dsid, size_t *guidLenOut) {
    if (guidLenOut) *guidLenOut = 0;
    if (dsid == 0ULL) return nil;
    char hwHex[48] = {};
    char path[160] = {};
    if (x910_current_device_guid_hex(hwHex, sizeof(hwHex))) {
        if (guidLenOut) *guidLenOut = strlen(hwHex);
        snprintf(path, sizeof(path), "/kbsync?dsid=%llu&hw=%s", (unsigned long long)dsid, hwHex);
    } else {
        snprintf(path, sizeof(path), "/kbsync?dsid=%llu", (unsigned long long)dsid);
    }
    NSDictionary *d = x910_ani_get(path, NULL);
    NSString *b64 = [d[@"kbsync"] isKindOfClass:NSString.class] ? d[@"kbsync"] : nil;
    NSData *pkt = b64.length ? [[NSData alloc] initWithBase64EncodedString:b64 options:0] : nil;
    return (pkt.length >= 64) ? pkt : nil;
}

static id x910_kb_sync_common(IMP orig, id self, SEL _cmd, id acctID, unsigned int tx, NSError **err) {
    uint64_t dsid = x910_resolve_active_store_dsid(acctID);
    int forceAni = __atomic_load_n(&gForceAnisetteKbsync, __ATOMIC_ACQUIRE);
    NSError *oe = nil;
    id res = nil;
    if (!forceAni) {
        res = orig ? ((id (*)(id, SEL, id, unsigned int, NSError **))orig)(self, _cmd, acctID, tx, &oe) : nil;
        NSUInteger origLen = [res isKindOfClass:NSData.class] ? [(NSData *)res length] : 0UL;
        x910_diag("[%s] AMSKeybag native tx=%u dsid=%d len=%lu err=%s:%ld",
                  gProcName, tx, dsid != 0ULL ? 1 : 0, (unsigned long)origLen,
                  oe ? (oe.domain.UTF8String ?: "nil") : "none", oe ? (long)oe.code : 0L);
        if (origLen > 0) {
            if (err) *err = oe;
            return res;
        }
    }
    NSDictionary *d = x910_fetch_ani_kbsync_dict(dsid);
    NSString *b64 = [d[@"kbsync"] isKindOfClass:NSString.class] ? d[@"kbsync"] : nil;
    NSString *aniGuid = [d[@"guid"] isKindOfClass:NSString.class] ? d[@"guid"] : nil;
    NSData *pkt = b64.length ? [[NSData alloc] initWithBase64EncodedString:b64 options:0] : nil;
    if (pkt.length >= 64) {
        x910_diag("[%s] AMSKeybag ani OK force=%d tx=%u bytes=%lu guidLen=%lu",
                  gProcName, forceAni, tx, (unsigned long)pkt.length, (unsigned long)aniGuid.length);
        if (err) *err = nil;
        return pkt;
    }
    if (err) *err = oe;
    return res;
}

static id x910_kb_acct(id self, SEL _cmd, id a, unsigned int tx, NSError **e) { return x910_kb_sync_common(gOrigKbAcct, self, _cmd, a, tx, e); }
static id x910_kb_leg(id self, SEL _cmd, id a, unsigned int tx, NSError **e) { return x910_kb_sync_common(gOrigKbLeg, self, _cmd, a, tx, e); }
static id x910_kb_swift(id self, SEL _cmd, id a, unsigned int tx, NSError **e) { return x910_kb_sync_common(gOrigKbSwift, self, _cmd, a, tx, e); }
static id x910_kb_typo(id self, SEL _cmd, id a, unsigned int tx, NSError **e) { return x910_kb_sync_common(gOrigKbTypo, self, _cmd, a, tx, e); }

static BOOL x910_kb_imp_common(IMP orig, id self, SEL _cmd, id data, NSError **err) {
    NSError *oe = nil;
    BOOL ok = orig ? ((BOOL (*)(id, SEL, id, NSError **))orig)(self, _cmd, data, &oe) : NO;
    if (ok) { if (err) *err = oe; return YES; }
    if ([data isKindOfClass:NSData.class] && [(NSData *)data length] > 0) {
        if (err) *err = nil;
        return YES;
    }
    if (err) *err = oe;
    return NO;
}
static BOOL x910_kb_imp(id self, SEL _cmd, id d, NSError **e) { return x910_kb_imp_common(gOrigKbImp, self, _cmd, d, e); }
static BOOL x910_kb_imp_leg(id self, SEL _cmd, id d, NSError **e) { return x910_kb_imp_common(gOrigKbImpLeg, self, _cmd, d, e); }
static BOOL x910_kb_imp_div(id self, SEL _cmd, id d, NSError **e) {
    NSError *oe = nil;
    BOOL ok = gOrigKbImpDiv ? ((BOOL (*)(id, SEL, id, NSError **))gOrigKbImpDiv)(self, _cmd, d, &oe) : NO;
    if (ok) { if (e) *e = oe; return YES; }
    if ([d isKindOfClass:NSData.class] && [(NSData *)d length] > 0) {
        x910_diag("[%s] AMSKeybag importDiversity fallback bytes=%lu orig=%ld",
                  gProcName, (unsigned long)[(NSData *)d length], oe ? (long)oe.code : 0L);
        if (e) *e = nil;
        return YES;
    }
    if (e) *e = oe;
    return NO;
}

static BOOL x910_ssv_gen_bag(id self, SEL _cmd, unsigned long long acctUID, unsigned int txType,
                             id machineIDData, NSData *__autoreleasing *outBagData, NSError *__autoreleasing *error) {
    NSError *oe = nil;
    NSData *ob = nil;
    BOOL ok = gOrigSsvGenBag
        ? ((BOOL (*)(id, SEL, unsigned long long, unsigned int, id, NSData *__autoreleasing *, NSError *__autoreleasing *))gOrigSsvGenBag)(
              self, _cmd, acctUID, txType, machineIDData, &ob, &oe)
        : NO;
    if (ok && ob.length > 0) {
        if (outBagData) *outBagData = ob;
        if (error) *error = oe;
        return YES;
    }
    size_t hwLen = 0;
    NSData *pkt = x910_fetch_kbsync_for_dsid(acctUID, &hwLen);
    if (pkt.length >= 64) {
        x910_diag("[%s] SSVSub genBag fallback OK tx=%u hwlen=%zu bytes=%lu orig=%ld",
                  gProcName, txType, hwLen, (unsigned long)pkt.length, oe ? (long)oe.code : 0L);
        if (outBagData) *outBagData = pkt;
        if (error) *error = nil;
        return YES;
    }
    x910_diag("[%s] SSVSub genBag FAIL tx=%u orig=%s:%ld",
              gProcName, txType, oe ? (oe.domain.UTF8String ?: "nil") : "none", oe ? (long)oe.code : 0L);
    if (outBagData) *outBagData = ob;
    if (error) *error = oe;
    return NO;
}

static BOOL x910_ssv_imp1(id self, SEL _cmd, id data, NSError *__autoreleasing *error) {
    NSError *oe = nil;
    BOOL ok = gOrigSsvImp1 ? ((BOOL (*)(id, SEL, id, NSError *__autoreleasing *))gOrigSsvImp1)(self, _cmd, data, &oe) : NO;
    x910_diag("[%s] SSVSub import1 ok=%d bytes=%lu err=%s:%ld",
              gProcName, ok ? 1 : 0, [data isKindOfClass:NSData.class] ? (unsigned long)[(NSData *)data length] : 0UL,
              oe ? (oe.domain.UTF8String ?: "nil") : "none", oe ? (long)oe.code : 0L);
    if (error) *error = oe;
    return ok;
}

static BOOL x910_ssv_imp2(id self, SEL _cmd, id data, id leaseInfo, NSError *__autoreleasing *error) {
    NSError *oe = nil;
    BOOL ok = gOrigSsvImp2 ? ((BOOL (*)(id, SEL, id, id, NSError *__autoreleasing *))gOrigSsvImp2)(self, _cmd, data, leaseInfo, &oe) : NO;
    x910_diag("[%s] SSVSub import2 ok=%d bytes=%lu lease=%lu err=%s:%ld",
              gProcName, ok ? 1 : 0,
              [data isKindOfClass:NSData.class] ? (unsigned long)[(NSData *)data length] : 0UL,
              [leaseInfo isKindOfClass:NSData.class] ? (unsigned long)[(NSData *)leaseInfo length] : 0UL,
              oe ? (oe.domain.UTF8String ?: "nil") : "none", oe ? (long)oe.code : 0L);
    if (error) *error = oe;
    return ok;
}

static id x910_ams_ani_action(id self, SEL _cmd, id actionName, id actionData, id account, long type, id bag) {
    NSString *actStr = [actionName isKindOfClass:NSString.class] ? (NSString *)actionName : nil;
    if (actStr.length) {
        x910_diag("[%s] AMSAnisette action=%s type=%ld", gProcName, actStr.UTF8String, type);
    }
    return gOrigAmsAniAction
        ? ((id (*)(id, SEL, id, id, id, long, id))gOrigAmsAniAction)(self, _cmd, actionName, actionData, account, type, bag)
        : nil;
}

static id x910_purch_encode(id self, SEL _cmd) {
    id info = [self respondsToSelector:sel_registerName("purchaseInfo")]
        ? ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("purchaseInfo")) : nil;
    id acct = (info && [info respondsToSelector:sel_registerName("account")])
        ? ((id (*)(id, SEL))objc_msgSend)(info, sel_registerName("account")) : nil;
    uint64_t dsid = x910_extract_acct_dsid(acct);
    if (dsid != 0ULL) __atomic_store_n(&gLastPurchaseDsid, dsid, __ATOMIC_RELEASE);
    BOOL hasAcct = (acct != nil);
    BOOL isFree = (info && [info respondsToSelector:sel_registerName("isFree")] &&
                   ((BOOL (*)(id, SEL))objc_msgSend)(info, sel_registerName("isFree")));
    BOOL addKb = (info && [info respondsToSelector:sel_registerName("addKBSync")] &&
                  ((BOOL (*)(id, SEL))objc_msgSend)(info, sel_registerName("addKBSync")));
    NSUInteger ahCnt = 0;
    if (info && [info respondsToSelector:sel_registerName("additionalHeaders")]) {
        id ah = ((id (*)(id, SEL))objc_msgSend)(info, sel_registerName("additionalHeaders"));
        if ([ah isKindOfClass:NSDictionary.class]) ahCnt = [(NSDictionary *)ah count];
    }
    x910_diag("[%s] AMSPurchaseRequestEncoder acct=%d free=%d addKb=%d addHdrs=%lu",
              gProcName, hasAcct ? 1 : 0, isFree ? 1 : 0, addKb ? 1 : 0, (unsigned long)ahCnt);
    return gOrigPurchEncode ? ((id (*)(id, SEL))gOrigPurchEncode)(self, _cmd) : nil;
}

static void x910_purch_proto_comp(id self, SEL _cmd, id task, id metrics, id decodedObj, id completion) {
    @try {
        NSURLRequest *req = [task respondsToSelector:sel_registerName("originalRequest")]
            ? ((id (*)(id, SEL))objc_msgSend)(task, sel_registerName("originalRequest")) : nil;
        NSString *path = req.URL.path ?: @"";
        if ([path hasSuffix:@"/buyProduct"]) {
            NSURLResponse *resp = [task respondsToSelector:sel_registerName("response")]
                ? ((id (*)(id, SEL))objc_msgSend)(task, sel_registerName("response")) : nil;
            NSHTTPURLResponse *httpResp = [resp isKindOfClass:NSHTTPURLResponse.class] ? (NSHTTPURLResponse *)resp : nil;
            long status = httpResp ? (long)httpResp.statusCode : 0L;
            BOOL hasMdAct = (httpResp && x910_dict_get_ci(httpResp.allHeaderFields, @"X-Apple-MD-Action") != nil);
            NSString *ft = @"none";
            NSUInteger songs = 0;
            BOOL hasKb = NO;
            long dStatus = -999L;
            NSMutableString *rkeys = [NSMutableString string];
            const char *objCls = decodedObj ? (object_getClassName(decodedObj) ?: "obj") : "nil";
            if ([decodedObj isKindOfClass:NSDictionary.class]) {
                NSDictionary *dict = (NSDictionary *)decodedObj;
                id fobj = dict[@"failureType"];
                if ([fobj isKindOfClass:NSNumber.class] || [fobj isKindOfClass:NSString.class]) ft = [fobj description];
                if ([dict[@"songList"] isKindOfClass:NSArray.class]) songs = [(NSArray *)dict[@"songList"] count];
                hasKb = (dict[@"keybag"] != nil);
                id sobj = dict[@"status"];
                if ([sobj respondsToSelector:@selector(longValue)]) dStatus = [sobj longValue];
                if (songs == 0) {
                    NSArray<NSString *> *sk = [[dict allKeys] sortedArrayUsingSelector:@selector(compare:)];
                    for (id k in sk) {
                        if ([k isKindOfClass:NSString.class]) {
                            if (rkeys.length > 0) [rkeys appendString:@","];
                            if (rkeys.length < 90) [rkeys appendString:(NSString *)k];
                        }
                    }
                }
            }
            x910_diag("[%s] buyResp http=%ld failType=%s songs=%lu kb=%d mdAct=%d cls=%s st=%ld rkeys=%s",
                      gProcName, status, ft.UTF8String ?: "none", (unsigned long)songs, hasKb ? 1 : 0,
                      hasMdAct ? 1 : 0, objCls, dStatus, rkeys.UTF8String ?: "");
            if (status >= 500 || (songs == 0 && ![ft isEqualToString:@"none"])) {
                __atomic_store_n(&gForceAnisetteKbsync, 1, __ATOMIC_RELEASE);
                x910_diag("[%s] buyResp HTTP %ld failType=%s -> armed gForceAnisetteKbsync=1",
                          gProcName, status, ft.UTF8String ?: "none");
            }
        }
    } @catch (NSException *ex) {}
    if (gOrigPurchProtoComp) {
        ((void (*)(id, SEL, id, id, id, id))gOrigPurchProtoComp)(self, _cmd, task, metrics, decodedObj, completion);
    }
}

static void x910_asd_start_purch(id self, SEL _cmd, id purchase, id handler) {
    if (handler) {
        void (^origCb)(id, NSError *) = [handler copy];
        void (^wrapped)(id, NSError *) = ^(id resp, NSError *err) {
            NSError *under = [err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class]
                ? err.userInfo[NSUnderlyingErrorKey] : nil;
            x910_diag("[%s] ASDPurchase done ok=%d err=%s:%ld under=%s:%ld",
                      gProcName, (resp != nil && err == nil) ? 1 : 0,
                      err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L,
                      under ? (under.domain.UTF8String ?: "nil") : "none", under ? (long)under.code : 0L);
            origCb(resp, err);
        };
        if (gOrigAsdStartPurch) {
            ((void (*)(id, SEL, id, id))gOrigAsdStartPurch)(self, _cmd, purchase, wrapped);
        }
        return;
    }
    if (gOrigAsdStartPurch) {
        ((void (*)(id, SEL, id, id))gOrigAsdStartPurch)(self, _cmd, purchase, handler);
    }
}

// ---- iTunesCloud (Apple Music): ICADIUtilities, ICADIProvisionSession, ICSAPSession, ICMusicSubscriptionFairPlayController, AVContentKey ----
static IMP gOrigIcAdiGen, gOrigIcProvInit, gOrigIcProvStart, gOrigIcProvEnd;
static BOOL gHookIcAdiGen, gHookIcProvInit, gHookIcProvStart, gHookIcProvEnd;
static IMP gOrigIcMdAction, gOrigIcMdSyncExec;
static BOOL gHookIcMdAction, gHookIcMdSyncExec;
static IMP gOrigIcSapSign, gOrigIcFpCtxSign, gOrigIcGetSig, gOrigIcDevHwPlat;
static BOOL gHookIcSapSign, gHookIcFpCtxSign, gHookIcGetSig, gHookIcDevHwPlat;
static IMP gOrigIcFpGenBag, gOrigIcFpGenLease, gOrigIcFpImp1, gOrigIcFpImp2, gOrigIcSubRespInit;
static BOOL gHookIcFpGenBag, gHookIcFpGenLease, gHookIcFpImp1, gHookIcFpImp2, gHookIcSubRespInit;
static IMP gOrigAvKeySpc, gOrigAvKeyRespErr;
static BOOL gHookAvKeySpc, gHookAvKeyRespErr;
static uint32_t gIcAdiLogCnt = 0;
static uint32_t gIcAdiFailCnt = 0;
static uint32_t gIcSapLogCnt = 0;
static uint32_t gIcGetSigLogCnt = 0;
static char kIcProvAcctKey = 0;
static char kIcProvSidKey = 0;

static bool x910_ic_device_guid_40hex(char *out, size_t cap) {
    if (!out || cap < 41) return false;
    if (x910_current_device_guid_hex(out, cap) && strlen(out) == 40) {
        return true;
    }
    Class icDevCls = objc_getClass("ICDeviceInfo");
    SEL curSel = sel_registerName("currentDeviceInfo");
    SEL guidSel = sel_registerName("deviceGUID");
    if (icDevCls && [(id)icDevCls respondsToSelector:curSel]) {
        id info = ((id (*)(id, SEL))objc_msgSend)((id)icDevCls, curSel);
        if (info && [info respondsToSelector:guidSel]) {
            id g = ((id (*)(id, SEL))objc_msgSend)(info, guidSel);
            if ([g isKindOfClass:NSString.class] && [(NSString *)g length] > 0) {
                char cand[48] = {};
                if (x910_sanitize_hex_guid([(NSString *)g UTF8String], cand, sizeof(cand)) && strlen(cand) == 40) {
                    strlcpy(out, cand, cap);
                    return true;
                }
            }
        }
    }
    return false;
}

static BOOL x910_ic_adi_gen(id self, SEL _cmd, uint64_t acctID, NSData *__autoreleasing *outMID,
                            NSData *__autoreleasing *outOTP, NSError *__autoreleasing *outErr) {
    bool isStore = (acctID == 0ULL || acctID >= (UINT64_MAX - 16ULL));
    if (!isStore && acctID != 0ULL) {
        __atomic_store_n(&gLastMusicDsid, acctID, __ATOMIC_RELEASE);
    }
    int st = 0;
    NSDictionary *d = nil;
    bool usedHw40 = false;
    if (isStore) {
        char hwHex[48] = {};
        if (x910_ic_device_guid_40hex(hwHex, sizeof(hwHex))) {
            char storePath[96];
            snprintf(storePath, sizeof(storePath), "/store?hw=%s", hwHex);
            d = x910_ani_get(storePath, &st);
            if (st == 200 && d) usedHw40 = true;
        }
        if (!usedHw40) {
            d = x910_ani_get("/store", &st);
        }
    } else {
        char path[64];
        snprintf(path, sizeof(path), "/md?dsid=%llu", (unsigned long long)acctID);
        d = x910_ani_get(path, &st);
    }
    NSString *midKey = isStore ? @"X-Apple-AMD-M" : @"X-Apple-MD-M";
    NSString *otpKey = isStore ? @"X-Apple-AMD" : @"X-Apple-MD";
    NSString *midB64 = [d[midKey] isKindOfClass:NSString.class] ? d[midKey] : nil;
    NSString *otpB64 = [d[otpKey] isKindOfClass:NSString.class] ? d[otpKey] : nil;
    NSData *mid = midB64.length ? [[NSData alloc] initWithBase64EncodedString:midB64 options:NSDataBase64DecodingIgnoreUnknownCharacters] : nil;
    NSData *otp = otpB64.length ? [[NSData alloc] initWithBase64EncodedString:otpB64 options:NSDataBase64DecodingIgnoreUnknownCharacters] : nil;
    if (st == 200 && mid.length > 0 && otp.length > 0) {
        if (outMID) *outMID = mid;
        if (outOTP) *outOTP = otp;
        if (outErr) *outErr = nil;
        if (__atomic_fetch_add(&gIcAdiLogCnt, 1, __ATOMIC_RELAXED) < 12) {
            x910_diag("[%s] ICADIUtilities %s OK mid=%lu otp=%lu",
                      gProcName, isStore ? (usedHw40 ? "AMD40" : "AMD") : "MD",
                      (unsigned long)mid.length, (unsigned long)otp.length);
        }
        return YES;
    }
    NSError *oe = nil;
    BOOL origOk = gOrigIcAdiGen
        ? ((BOOL (*)(id, SEL, uint64_t, NSData *__autoreleasing *, NSData *__autoreleasing *, NSError *__autoreleasing *))gOrigIcAdiGen)(
              self, _cmd, acctID, outMID, outOTP, &oe)
        : NO;
    if (outErr) *outErr = oe;
    if (__atomic_fetch_add(&gIcAdiFailCnt, 1, __ATOMIC_RELAXED) < 8) {
        x910_diag("[%s] ICADIUtilities fallback isStore=%d http=%d origOk=%d err=%s:%ld",
                  gProcName, isStore ? 1 : 0, st, origOk ? 1 : 0,
                  oe ? (oe.domain.UTF8String ?: "nil") : "none", oe ? (long)oe.code : 0L);
    }
    return origOk;
}

typedef id (*X910IcProvInitFn)(__attribute__((ns_consumed)) id, SEL, uint64_t)
    __attribute__((ns_returns_retained));

static __attribute__((ns_returns_retained)) id x910_ic_prov_init(__attribute__((ns_consumed)) id self, SEL _cmd, uint64_t acctID) {
    id obj = gOrigIcProvInit ? ((X910IcProvInitFn)gOrigIcProvInit)(self, _cmd, acctID) : self;
    if (obj) {
        objc_setAssociatedObject(obj, &kIcProvAcctKey, @(acctID), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return obj;
}

static void x910_ic_md_action(id self, SEL _cmd, id action, id data, id reqCtx, long long ver, id comp) {
    NSString *actStr = [action isKindOfClass:NSString.class] ? (NSString *)action : @"nil";
    NSUInteger dlen = [data isKindOfClass:NSData.class] ? [(NSData *)data length] : 0UL;
    x910_diag("[%s] ICMachineDataAction act=%s ver=%lld len=%lu",
              gProcName, actStr.UTF8String ?: "nil", ver, (unsigned long)dlen);
    if (gOrigIcMdAction) {
        ((void (*)(id, SEL, id, id, id, long long, id))gOrigIcMdAction)(self, _cmd, action, data, reqCtx, ver, comp);
    }
}

static void x910_ic_md_sync_exec(id self, SEL _cmd) {
    long long ver = [self respondsToSelector:sel_registerName("protocolVersion")]
        ? ((long long (*)(id, SEL))objc_msgSend)(self, sel_registerName("protocolVersion")) : 0LL;
    uint64_t dsid = 0ULL;
    if ([self respondsToSelector:sel_registerName("requestContext")]) {
        id rc = ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("requestContext"));
        id ident = (rc && [rc respondsToSelector:sel_registerName("identity")])
            ? ((id (*)(id, SEL))objc_msgSend)(rc, sel_registerName("identity")) : nil;
        if (ident && [ident respondsToSelector:sel_registerName("DSID")]) {
            dsid = x910_extract_id_dsid(((id (*)(id, SEL))objc_msgSend)(ident, sel_registerName("DSID")));
        }
    }
    int st = 0;
    if (ver == 2LL) {
        char hwHex[48] = {};
        if (x910_ic_device_guid_40hex(hwHex, sizeof(hwHex))) {
            char epath[96];
            snprintf(epath, sizeof(epath), "/store/erase?hw=%s", hwHex);
            (void)x910_loopback_http(6969, "POST", epath, NULL, nil, 5, &st);
        } else {
            (void)x910_loopback_http(6969, "POST", "/store/erase", NULL, nil, 5, &st);
        }
    } else if (dsid != 0ULL) {
        char path[64];
        snprintf(path, sizeof(path), "/md/erase?dsid=%llu", (unsigned long long)dsid);
        (void)x910_loopback_http(6969, "POST", path, NULL, nil, 5, &st);
    }
    x910_diag("[%s] ICMachineDataSyncOp erase->orig ver=%lld dsid=%d http=%d",
              gProcName, ver, dsid != 0ULL ? 1 : 0, st);
    if (gOrigIcMdSyncExec) ((void (*)(id, SEL))gOrigIcMdSyncExec)(self, _cmd);
}

static BOOL x910_ic_prov_start(id self, SEL _cmd, NSData *serverData, NSData *__autoreleasing *outClientData,
                               NSError *__autoreleasing *outErr) {
    NSNumber *acctNum = objc_getAssociatedObject(self, &kIcProvAcctKey);
    uint64_t acctID = acctNum ? acctNum.unsignedLongLongValue : 0ULL;
    bool isStore = (acctID == 0ULL || acctID >= (UINT64_MAX - 16ULL));
    if (![serverData isKindOfClass:NSData.class] || !serverData.length) {
        return gOrigIcProvStart
            ? ((BOOL (*)(id, SEL, NSData *, NSData *__autoreleasing *, NSError *__autoreleasing *))gOrigIcProvStart)(
                  self, _cmd, serverData, outClientData, outErr)
            : NO;
    }
    char path[64];
    if (isStore) strlcpy(path, "/store/start", sizeof(path));
    else snprintf(path, sizeof(path), "/md/start?dsid=%llu", (unsigned long long)acctID);
    int st = 0;
    NSData *resp = x910_loopback_http(6969, "POST", path, "application/octet-stream", serverData, 15, &st);
    if (st == 200 && resp.length) {
        id parsed = [NSJSONSerialization JSONObjectWithData:resp options:0 error:nil];
        if ([parsed isKindOfClass:NSDictionary.class]) {
            uint32_t sid = [parsed[@"session_id"] isKindOfClass:NSNumber.class] ? [parsed[@"session_id"] unsignedIntValue] : 0u;
            NSString *cpimB64 = [parsed[@"cpim"] isKindOfClass:NSString.class] ? parsed[@"cpim"] : nil;
            NSData *cpim = cpimB64.length ? [[NSData alloc] initWithBase64EncodedString:cpimB64 options:NSDataBase64DecodingIgnoreUnknownCharacters] : nil;
            if (sid > 0 && cpim.length > 0) {
                objc_setAssociatedObject(self, &kIcProvSidKey, @(sid), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
                if (outClientData) *outClientData = cpim;
                if (outErr) *outErr = nil;
                x910_diag("[%s] ICADIProv start OK isStore=%d sid=%u cpim=%lu", gProcName, isStore ? 1 : 0, sid, (unsigned long)cpim.length);
                return YES;
            }
        }
    }
    x910_diag("[%s] ICADIProv start FAIL isStore=%d http=%d", gProcName, isStore ? 1 : 0, st);
    return gOrigIcProvStart
        ? ((BOOL (*)(id, SEL, NSData *, NSData *__autoreleasing *, NSError *__autoreleasing *))gOrigIcProvStart)(
              self, _cmd, serverData, outClientData, outErr)
        : NO;
}

static BOOL x910_ic_prov_end(id self, SEL _cmd, NSData *msgData, NSData *tkData, NSError *__autoreleasing *outErr) {
    NSNumber *sidNum = objc_getAssociatedObject(self, &kIcProvSidKey);
    uint32_t sid = sidNum ? sidNum.unsignedIntValue : 0u;
    if (sid == 0u || ![msgData isKindOfClass:NSData.class] || ![tkData isKindOfClass:NSData.class]) {
        return gOrigIcProvEnd
            ? ((BOOL (*)(id, SEL, NSData *, NSData *, NSError *__autoreleasing *))gOrigIcProvEnd)(self, _cmd, msgData, tkData, outErr)
            : NO;
    }
    NSNumber *acctNum = objc_getAssociatedObject(self, &kIcProvAcctKey);
    uint64_t acctID = acctNum ? acctNum.unsignedLongLongValue : 0ULL;
    bool isStore = (acctID == 0ULL || acctID >= (UINT64_MAX - 16ULL));
    NSString *siStr = [msgData base64EncodedStringWithOptions:0];
    NSString *tkStr = [tkData base64EncodedStringWithOptions:0];
    NSData *body = [NSJSONSerialization dataWithJSONObject:@{@"settingInfo": siStr ?: @"", @"transportKey": tkStr ?: @""} options:0 error:nil];
    char path[96];
    if (isStore) snprintf(path, sizeof(path), "/store/finish?session_id=%u", sid);
    else snprintf(path, sizeof(path), "/md/finish?dsid=%llu&session_id=%u", (unsigned long long)acctID, sid);
    int st = 0;
    (void)x910_loopback_http(6969, "POST", path, "application/json", body, 15, &st);
    objc_setAssociatedObject(self, &kIcProvSidKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    x910_diag("[%s] ICADIProv end isStore=%d sid=%u http=%d", gProcName, isStore ? 1 : 0, sid, st);
    if (st == 200) {
        if (outErr) *outErr = nil;
        return YES;
    }
    if (outErr) *outErr = [NSError errorWithDomain:@"ICError" code:-7000 userInfo:@{NSLocalizedDescriptionKey: @"ICADIProv finish failed"}];
    return NO;
}

static void x910_ic_sap_sign(id self, SEL _cmd, NSData *data, void (^comp)(NSData *, NSError *)) {
    if (comp && [data isKindOfClass:NSData.class]) {
        void (^cb)(NSData *, NSError *) = [comp copy];
        NSData *payload = [data copy];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            NSData *sig = x910_sapd_sign(payload);
            if (sig.length > 0) {
                if (__atomic_fetch_add(&gIcSapLogCnt, 1, __ATOMIC_RELAXED) < 12) {
                    x910_diag("[%s] ICSAPSession sign OK in=%lu sig=%lu", gProcName, (unsigned long)payload.length, (unsigned long)sig.length);
                }
                cb(sig, nil);
                return;
            }
            if (gOrigIcSapSign) {
                ((void (*)(id, SEL, NSData *, void (^)(NSData *, NSError *)))gOrigIcSapSign)(self, _cmd, payload, cb);
            } else {
                cb(nil, nil);
            }
        });
        return;
    }
    if (gOrigIcSapSign) {
        ((void (*)(id, SEL, NSData *, void (^)(NSData *, NSError *)))gOrigIcSapSign)(self, _cmd, data, comp);
    }
}

static BOOL x910_ic_fpctx_sign(id self, SEL _cmd, NSData *data, NSData *__autoreleasing *outSig, NSError *__autoreleasing *outErr) {
    if ([data isKindOfClass:NSData.class]) {
        NSData *sig = x910_sapd_sign(data);
        if (sig.length > 0) {
            if (outSig) *outSig = sig;
            if (outErr) *outErr = nil;
            return YES;
        }
    }
    return gOrigIcFpCtxSign
        ? ((BOOL (*)(id, SEL, NSData *, NSData *__autoreleasing *, NSError *__autoreleasing *))gOrigIcFpCtxSign)(self, _cmd, data, outSig, outErr)
        : NO;
}

static id x910_ic_dev_hw_plat(id self, SEL _cmd) {
    id v = gOrigIcDevHwPlat ? ((id (*)(id, SEL))gOrigIcDevHwPlat)(self, _cmd) : nil;
    if ([v isKindOfClass:NSString.class] && [(NSString *)v length] > 0) return v;
    return @"t8142";
}

static void x910_ic_get_sig(id self, SEL _cmd, id urlReq, id bag, id comp) {
    const char *sig = x910_block_sig(comp);
    if (comp && sig && strcmp(sig, "v24@?0@\"NSData\"8@\"NSError\"16") == 0) {
        void (^origCb)(NSData *, NSError *) = [comp copy];
        NSURLRequest *reqCopy = [urlReq isKindOfClass:NSURLRequest.class] ? (NSURLRequest *)urlReq : nil;
        void (^wrapped)(NSData *, NSError *) = ^(NSData *sdata, NSError *err) {
            NSData *sd = [sdata isKindOfClass:NSData.class] ? sdata : nil;
            NSError *ne = [err isKindOfClass:NSError.class] ? err : nil;
            if ((sd.length > 0 || ne != nil) && __atomic_fetch_add(&gIcGetSigLogCnt, 1, __ATOMIC_RELAXED) < 12) {
                x910_diag("[%s] ICStoreReq getSig len=%lu err=%s:%ld",
                          gProcName, (unsigned long)sd.length,
                          ne ? (ne.domain.UTF8String ?: "nil") : "none", ne ? (long)ne.code : 0L);
            }
            if (sd.length == 0 && ne != nil && reqCopy && reqCopy.HTTPBody.length > 0) {
                NSData *sapSig = x910_sapd_sign(reqCopy.HTTPBody);
                if (sapSig.length > 0) {
                    x910_diag("[%s] ICStoreReq getSig sapd fallback len=%lu", gProcName, (unsigned long)sapSig.length);
                    origCb(sapSig, nil);
                    return;
                }
            }
            origCb(sdata, err);
        };
        if (gOrigIcGetSig) {
            ((void (*)(id, SEL, id, id, id))gOrigIcGetSig)(self, _cmd, urlReq, bag, wrapped);
        }
        return;
    }
    x910_diag("[%s] ICStoreReq getSig raw sig=%s", gProcName, sig ?: "nil");
    if (gOrigIcGetSig) {
        ((void (*)(id, SEL, id, id, id))gOrigIcGetSig)(self, _cmd, urlReq, bag, comp);
    }
}

static void x910_ic_fp_gen_bag(id self, SEL _cmd, uint64_t acctUID, uint32_t txType, id midData, void (^comp)(NSData *, NSError *)) {
    if (acctUID != 0ULL && acctUID < (UINT64_MAX - 16ULL)) {
        __atomic_store_n(&gLastMusicDsid, acctUID, __ATOMIC_RELEASE);
    }
    if (comp) {
        void (^origCb)(NSData *, NSError *) = [comp copy];
        void (^wrapped)(NSData *, NSError *) = ^(NSData *bagData, NSError *err) {
            NSData *bd = [bagData isKindOfClass:NSData.class] ? bagData : nil;
            NSError *ne = [err isKindOfClass:NSError.class] ? err : nil;
            if (bd.length > 0 && !ne) {
                x910_diag("[%s] ICMusicFP genBag native OK tx=%u len=%lu", gProcName, txType, (unsigned long)bd.length);
                origCb(bagData, nil);
                return;
            }
            size_t hwLen = 0;
            NSData *pkt = x910_fetch_kbsync_for_dsid(acctUID, &hwLen);
            if (pkt.length >= 64) {
                x910_diag("[%s] ICMusicFP genBag fallback OK tx=%u hw=%zu len=%lu nativeErr=%s:%ld",
                          gProcName, txType, hwLen, (unsigned long)pkt.length,
                          ne ? (ne.domain.UTF8String ?: "nil") : "none", ne ? (long)ne.code : 0L);
                origCb(pkt, nil);
                return;
            }
            x910_diag("[%s] ICMusicFP genBag FAIL tx=%u nativeErr=%s:%ld",
                      gProcName, txType, ne ? (ne.domain.UTF8String ?: "nil") : "none", ne ? (long)ne.code : 0L);
            origCb(bagData, err);
        };
        if (gOrigIcFpGenBag) {
            ((void (*)(id, SEL, uint64_t, uint32_t, id, void (^)(NSData *, NSError *)))gOrigIcFpGenBag)(
                self, _cmd, acctUID, txType, midData, wrapped);
        }
        return;
    }
    if (gOrigIcFpGenBag) {
        ((void (*)(id, SEL, uint64_t, uint32_t, id, void (^)(NSData *, NSError *)))gOrigIcFpGenBag)(
            self, _cmd, acctUID, txType, midData, comp);
    }
}

static void x910_ic_fp_gen_lease(id self, SEL _cmd, uint64_t acctUID, uint32_t txType, id certData, id assetData, id comp) {
    if (acctUID != 0ULL && acctUID < (UINT64_MAX - 16ULL)) {
        __atomic_store_n(&gLastMusicDsid, acctUID, __ATOMIC_RELEASE);
    }
    const char *bsig = x910_block_sig(comp);
    x910_diag("[%s] ICMusicFP genLease call tx=%u cert=%lu asset=%lu sig=%s",
              gProcName, txType,
              [certData isKindOfClass:NSData.class] ? (unsigned long)[(NSData *)certData length] : 0UL,
              [assetData isKindOfClass:NSData.class] ? (unsigned long)[(NSData *)assetData length] : 0UL,
              bsig ?: "nil");
    if (gOrigIcFpGenLease) {
        ((void (*)(id, SEL, uint64_t, uint32_t, id, id, id))gOrigIcFpGenLease)(
            self, _cmd, acctUID, txType, certData, assetData, comp);
    }
}

static void x910_ic_fp_imp1(id self, SEL _cmd, NSData *kbData, id comp) {
    const char *bsig = x910_block_sig(comp);
    x910_diag("[%s] ICMusicFP import1 call bytes=%lu sig=%s",
              gProcName, [kbData isKindOfClass:NSData.class] ? (unsigned long)kbData.length : 0UL,
              bsig ?: "nil");
    if (comp && bsig && strcmp(bsig, "v16@?0@\"NSError\"8") == 0) {
        void (^origCb)(NSError *) = [comp copy];
        void (^wrapped)(NSError *) = ^(NSError *err) {
            NSError *ne = [err isKindOfClass:NSError.class] ? err : nil;
            x910_diag("[%s] ICMusicFP import1 done err=%s:%ld",
                      gProcName, ne ? (ne.domain.UTF8String ?: "nil") : "none", ne ? (long)ne.code : 0L);
            origCb(err);
        };
        if (gOrigIcFpImp1) ((void (*)(id, SEL, NSData *, id))gOrigIcFpImp1)(self, _cmd, kbData, wrapped);
        return;
    }
    if (gOrigIcFpImp1) ((void (*)(id, SEL, NSData *, id))gOrigIcFpImp1)(self, _cmd, kbData, comp);
}

static void x910_ic_fp_imp2(id self, SEL _cmd, NSData *kbData, NSData *leaseData, id comp) {
    const char *bsig = x910_block_sig(comp);
    x910_diag("[%s] ICMusicFP import2 call kb=%lu lease=%lu sig=%s",
              gProcName,
              [kbData isKindOfClass:NSData.class] ? (unsigned long)kbData.length : 0UL,
              [leaseData isKindOfClass:NSData.class] ? (unsigned long)leaseData.length : 0UL,
              bsig ?: "nil");
    if (comp && bsig && strcmp(bsig, "v16@?0@\"NSError\"8") == 0) {
        void (^origCb)(NSError *) = [comp copy];
        void (^wrapped)(NSError *) = ^(NSError *err) {
            NSError *ne = [err isKindOfClass:NSError.class] ? err : nil;
            x910_diag("[%s] ICMusicFP import2 done err=%s:%ld",
                      gProcName, ne ? (ne.domain.UTF8String ?: "nil") : "none", ne ? (long)ne.code : 0L);
            origCb(err);
        };
        if (gOrigIcFpImp2) ((void (*)(id, SEL, NSData *, NSData *, id))gOrigIcFpImp2)(self, _cmd, kbData, leaseData, wrapped);
        return;
    }
    if (gOrigIcFpImp2) ((void (*)(id, SEL, NSData *, NSData *, id))gOrigIcFpImp2)(self, _cmd, kbData, leaseData, comp);
}

typedef id (*X910IcSubRespInitFn)(__attribute__((ns_consumed)) id, SEL, NSDictionary *, id, id)
    __attribute__((ns_returns_retained));

static __attribute__((ns_returns_retained)) id x910_ic_sub_resp_init(__attribute__((ns_consumed)) id self, SEL _cmd, NSDictionary *dict, id reqDate, id urlBag) {
    NSUInteger fileAssets = 0;
    BOOL hasHls = NO;
    BOOL stripHls = NO;
    NSDictionary *effDict = dict;
    int curMode = __atomic_load_n(&gSubPlaybackMode, __ATOMIC_ACQUIRE);
    if ([dict isKindOfClass:NSDictionary.class]) {
        id sl = dict[@"songList"];
        if ([sl isKindOfClass:NSArray.class] && [(NSArray *)sl count] > 0) {
            NSArray *songs = (NSArray *)sl;
            id item0 = songs[0];
            if ([item0 isKindOfClass:NSDictionary.class]) {
                id a = item0[@"assets"];
                if ([a isKindOfClass:NSArray.class]) fileAssets = [(NSArray *)a count];
                id h = item0[@"hls-playlist-url"];
                hasHls = ([h isKindOfClass:NSString.class] && [(NSString *)h length] > 0);
            }
            if (curMode >= 1) {
                NSMutableArray *newSongs = [NSMutableArray arrayWithCapacity:songs.count];
                for (id it in songs) {
                    if ([it isKindOfClass:NSDictionary.class]) {
                        NSDictionary *itd = (NSDictionary *)it;
                        id a = itd[@"assets"];
                        BOOL itHasAssets = ([a isKindOfClass:NSArray.class] && [(NSArray *)a count] > 0);
                        id h = itd[@"hls-playlist-url"];
                        BOOL itHasHls = ([h isKindOfClass:NSString.class] && [(NSString *)h length] > 0);
                        if (itHasAssets && itHasHls) {
                            NSMutableDictionary *mit = [itd mutableCopy];
                            [mit removeObjectForKey:@"hls-playlist-url"];
                            [mit removeObjectForKey:@"hls-key-cert-url"];
                            [mit removeObjectForKey:@"hls-key-server-url"];
                            [newSongs addObject:[mit copy]];
                            stripHls = YES;
                            continue;
                        }
                    }
                    [newSongs addObject:it];
                }
                if (stripHls) {
                    NSMutableDictionary *md = [dict mutableCopy];
                    md[@"songList"] = [newSongs copy];
                    effDict = [md copy];
                }
            }
        }
    }
    id obj = gOrigIcSubRespInit ? ((X910IcSubRespInitFn)gOrigIcSubRespInit)(self, _cmd, effDict, reqDate, urlBag) : nil;
    if (obj) {
        NSUInteger icnt = 0, klen = 0, llen = 0;
        NSError *se = nil;
        BOOL hasDlg = NO;
        if ([obj respondsToSelector:sel_registerName("items")]) {
            id its = ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("items"));
            if ([its isKindOfClass:NSArray.class]) icnt = [(NSArray *)its count];
        }
        if ([obj respondsToSelector:sel_registerName("subscriptionKeyBagData")]) {
            id kd = ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("subscriptionKeyBagData"));
            if ([kd isKindOfClass:NSData.class]) klen = [(NSData *)kd length];
        }
        if ([obj respondsToSelector:sel_registerName("leaseInfoData")]) {
            id ld = ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("leaseInfoData"));
            if ([ld isKindOfClass:NSData.class]) llen = [(NSData *)ld length];
        }
        if ([obj respondsToSelector:sel_registerName("serverError")]) {
            id e = ((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("serverError"));
            if ([e isKindOfClass:NSError.class]) se = (NSError *)e;
        }
        if ([obj respondsToSelector:sel_registerName("dialog")]) {
            hasDlg = (((id (*)(id, SEL))objc_msgSend)(obj, sel_registerName("dialog")) != nil);
        }
        NSString *ft = nil;
        long dStatus = -999L;
        NSMutableString *rkeys = [NSMutableString string];
        if ([dict isKindOfClass:NSDictionary.class]) {
            id fobj = dict[@"failureType"];
            if ([fobj isKindOfClass:NSNumber.class] || [fobj isKindOfClass:NSString.class]) {
                ft = [fobj description];
            }
            id sobj = dict[@"status"];
            if ([sobj respondsToSelector:@selector(longValue)]) {
                dStatus = [sobj longValue];
            }
            if (icnt == 0) {
                NSArray<NSString *> *sk = [[dict allKeys] sortedArrayUsingSelector:@selector(compare:)];
                for (id k in sk) {
                    if ([k isKindOfClass:NSString.class]) {
                        if (rkeys.length > 0) [rkeys appendString:@","];
                        if (rkeys.length < 100) [rkeys appendString:(NSString *)k];
                    }
                }
            }
        }
        if (icnt == 0) {
            int prevMode = __atomic_load_n(&gSubPlaybackMode, __ATOMIC_ACQUIRE);
            int nextMode = (prevMode < 1) ? 1 : 1;
            __atomic_store_n(&gSubPlaybackMode, nextMode, __ATOMIC_RELEASE);
            x910_diag("[%s] ICSubPlaybackResp items=0 kb=%lu lease=%lu failType=%s st=%ld err=%s:%ld next=%d rkeys=%s",
                      gProcName, (unsigned long)klen, (unsigned long)llen,
                      ft.length ? ft.UTF8String : "none", dStatus,
                      se ? (se.domain.UTF8String ?: "nil") : "none", se ? (long)se.code : 0L,
                      nextMode, rkeys.UTF8String ?: "");
            if ([dict isKindOfClass:NSDictionary.class]) {
                id cmsg = dict[@"customerMessage"] ?: dict[@"failureMessage"];
                if ([cmsg isKindOfClass:NSString.class] && [(NSString *)cmsg length] > 0) {
                    const char *rawMsg = [(NSString *)cmsg UTF8String];
                    if (rawMsg) {
                        char cleanMsg[80] = {};
                        size_t j = 0;
                        for (size_t i = 0; rawMsg[i] && j + 1 < sizeof(cleanMsg); ++i) {
                            unsigned char c = (unsigned char)rawMsg[i];
                            if (c == '\r' || c == '\n') c = ' ';
                            else if (c == '@') c = '_';
                            if (c >= 32 && c < 127) cleanMsg[j++] = (char)c;
                        }
                        if (j > 0) {
                            x910_diag("[%s] ICSubPlaybackMsg failType=%s msg=%s",
                                      gProcName, ft.length ? ft.UTF8String : "none", cleanMsg);
                        }
                    }
                }
            }
        } else {
            x910_diag("[%s] ICSubPlaybackResp items=%lu kb=%lu lease=%lu assets=%lu hls=%d stripHls=%d failType=%s st=%ld err=%s:%ld dlg=%d",
                      gProcName, (unsigned long)icnt, (unsigned long)klen, (unsigned long)llen,
                      (unsigned long)fileAssets, hasHls ? 1 : 0, stripHls ? 1 : 0,
                      ft.length ? ft.UTF8String : "none", dStatus,
                      se ? (se.domain.UTF8String ?: "nil") : "none", se ? (long)se.code : 0L,
                      hasDlg ? 1 : 0);
        }
    }
    return obj;
}

static void x910_av_key_spc(id self, SEL _cmd, NSData *appCert, NSData *contentId, NSDictionary *opts,
                            void (^comp)(NSData *, NSError *)) {
    if (comp) {
        void (^origCb)(NSData *, NSError *) = [comp copy];
        void (^wrapped)(NSData *, NSError *) = ^(NSData *spc, NSError *err) {
            NSError *under = [err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class]
                ? err.userInfo[NSUnderlyingErrorKey] : nil;
            if (err != nil) {
                __atomic_store_n(&gSubPlaybackMode, 1, __ATOMIC_RELEASE);
            }
            x910_diag("[%s] AVContentKey SPC len=%lu err=%s:%ld under=%s:%ld",
                      gProcName, (unsigned long)spc.length,
                      err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L,
                      under ? (under.domain.UTF8String ?: "nil") : "none", under ? (long)under.code : 0L);
            origCb(spc, err);
        };
        if (gOrigAvKeySpc) {
            ((void (*)(id, SEL, NSData *, NSData *, NSDictionary *, void (^)(NSData *, NSError *)))gOrigAvKeySpc)(
                self, _cmd, appCert, contentId, opts, wrapped);
        }
        return;
    }
    if (gOrigAvKeySpc) {
        ((void (*)(id, SEL, NSData *, NSData *, NSDictionary *, void (^)(NSData *, NSError *)))gOrigAvKeySpc)(
            self, _cmd, appCert, contentId, opts, comp);
    }
}

static void x910_av_key_resp_err(id self, SEL _cmd, NSError *err) {
    NSError *under = [err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class]
        ? err.userInfo[NSUnderlyingErrorKey] : nil;
    x910_diag("[%s] AVContentKey respErr=%s:%ld under=%s:%ld",
              gProcName,
              err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L,
              under ? (under.domain.UTF8String ?: "nil") : "none", under ? (long)under.code : 0L);
    if (gOrigAvKeyRespErr) ((void (*)(id, SEL, NSError *))gOrigAvKeyRespErr)(self, _cmd, err);
}

// ---- ISAMSBagShim, Reverse Push Disable, and /auth/v1/native -> /auth/v1/native/fast ----
static Class gBagValueClass, gFailingBagValueClass;
static IMP gFrozenBagImp, gOrigBagArray, gOrigBagValue, gOrigNsDataTask, gOrigNsDataTaskComp, gOrigIcCreateTask, gOrigAmsSessCreate, gOrigShouldRp;
static BOOL gHookBagArray, gHookBagValue, gHookFpUA, gHookFpUAShared, gHookNsDataTask, gHookNsDataTaskComp, gHookIcCreateTask, gHookAmsSessCreate;
static BOOL gHookRpDef, gHookShouldRp, gHookNoRemDef, gHookNoRemEnc;
static _Thread_local int tInNsDataTask = 0;
static char kSubPatchedKey = 0;
static char kBuyPatchedKey = 0;

static NSArray *x910_absinthe_requests(void) {
    static NSArray *cached;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSData *d = [NSData dataWithBytesNoCopy:(void *)kAbsintheRequestsJson length:strlen(kAbsintheRequestsJson) freeWhenDone:NO];
        id p = [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];
        if ([p isKindOfClass:NSArray.class]) cached = p;
    });
    return cached;
}

static id x910_frozen_bag_value(id key, NSUInteger vt) {
    if (vt != 0 || !gBagValueClass || !gFrozenBagImp) return nil;
    NSArray *reqs = x910_absinthe_requests();
    return reqs ? ((id (*)(id, SEL, id, id, NSUInteger))gFrozenBagImp)(
        gBagValueClass, sel_registerName("frozenBagValueWithKey:value:valueType:"), key, reqs, vt) : nil;
}

static BOOL x910_bag_missing(id r) { return !r || (gFailingBagValueClass && [r isKindOfClass:gFailingBagValueClass]); }

static id x910_bag_array(id self, SEL _cmd, id key) {
    id r = gOrigBagArray ? ((id (*)(id, SEL, id))gOrigBagArray)(self, _cmd, key) : nil;
    if ([key isKindOfClass:NSString.class] && [key isEqualToString:@"absinthe-requests"] && x910_bag_missing(r)) {
        id f = x910_frozen_bag_value(key, 0);
        if (f) return f;
    }
    return r;
}

static id x910_bag_val(id self, SEL _cmd, id key, NSUInteger vt) {
    id r = gOrigBagValue ? ((id (*)(id, SEL, id, NSUInteger))gOrigBagValue)(self, _cmd, key, vt) : nil;
    if (vt == 0 && [key isKindOfClass:NSString.class] && [key isEqualToString:@"absinthe-requests"] && x910_bag_missing(r)) {
        id f = x910_frozen_bag_value(key, vt);
        if (f) return f;
    }
    return r;
}

static id x910_should_enable_rp(id self, SEL _cmd, id task) {
    Class pCls = objc_getClass("AMSPromise");
    Class bCls = objc_getClass("AMSBoolean");
    if (pCls && bCls) {
        id noObj = ((id (*)(id, SEL, BOOL))objc_msgSend)((id)bCls, sel_registerName("booleanWithBool:"), NO);
        id prom = noObj ? ((id (*)(id, SEL, id))objc_msgSend)((id)pCls, sel_registerName("promiseWithResult:"), noObj) : nil;
        if (prom) return prom;
    }
    return gOrigShouldRp ? ((id (*)(id, SEL, id))gOrigShouldRp)(self, _cmd, task) : nil;
}

static NSURLRequest *x910_rewrite_auth_native(NSURLRequest *req) {
    @try {
        NSURL *u = req.URL;
        if (u && [u.host isEqualToString:@"auth.itunes.apple.com"] && [u.path isEqualToString:@"/auth/v1/native"]) {
            NSURLComponents *comps = [NSURLComponents componentsWithURL:u resolvingAgainstBaseURL:NO];
            if (comps) {
                comps.path = @"/auth/v1/native/fast";
                NSMutableURLRequest *mreq = [req mutableCopy];
                mreq.URL = comps.URL;
                x910_diag("[%s] auth_native -> /auth/v1/native/fast", gProcName);
                return mreq;
            }
        }
    } @catch (NSException *ex) {}
    return req;
}

static NSData *x910_gunzip_data(NSData *data) {
    if (data.length < 2) return nil;
    z_stream strm = {};
    strm.next_in = (Bytef *)data.bytes;
    strm.avail_in = (uInt)data.length;
    if (inflateInit2(&strm, 15 + 32) != Z_OK) return nil;
    NSMutableData *out = [NSMutableData dataWithLength:data.length * 4 + 256];
    int status = Z_OK;
    while (status == Z_OK) {
        if (strm.total_out >= out.length) {
            if (out.length > 8 * 1024 * 1024) {
                inflateEnd(&strm);
                return nil;
            }
            [out increaseLengthBy:data.length * 2 + 1024];
        }
        strm.next_out = (Bytef *)out.mutableBytes + strm.total_out;
        strm.avail_out = (uInt)(out.length - strm.total_out);
        status = inflate(&strm, Z_SYNC_FLUSH);
    }
    NSUInteger total = strm.total_out;
    inflateEnd(&strm);
    if (status != Z_STREAM_END) return nil;
    [out setLength:total];
    return out;
}

static NSURLRequest *x910_inspect_or_patch_subplayback(NSURLRequest *req) {
    @try {
        NSURL *u = req.URL;
        if (!u || !u.path || [u.path rangeOfString:@"subPlaybackDispatch" options:NSCaseInsensitiveSearch].location == NSNotFound) {
            return req;
        }
        if ([objc_getAssociatedObject(req, &kSubPatchedKey) boolValue]) {
            return req;
        }
        NSDictionary *hdrs = req.allHTTPHeaderFields ?: @{};
        BOOL hasMd = (x910_dict_get_ci(hdrs, @"X-Apple-MD") != nil);
        BOOL hasAmd = (x910_dict_get_ci(hdrs, @"X-Apple-AMD") != nil);
        BOOL hasImd = (x910_dict_get_ci(hdrs, @"X-Apple-I-MD") != nil);
        BOOL hasSig = (x910_dict_get_ci(hdrs, @"X-Apple-ActionSignature") != nil);
        BOOL hasSf = (x910_dict_get_ci(hdrs, @"X-Apple-Store-Front") != nil);
        id hdrDsidObj = x910_dict_get_ci(hdrs, @"X-DSID");
        uint64_t hdrDsid = x910_extract_id_dsid(hdrDsidObj);

        NSURLComponents *comps = [NSURLComponents componentsWithURL:u resolvingAgainstBaseURL:NO];
        NSUInteger qGuidLen = 0;
        for (NSURLQueryItem *qi in comps.queryItems) {
            if ([qi.name.lowercaseString isEqualToString:@"guid"]) {
                qGuidLen = qi.value.length;
                break;
            }
        }

        NSData *rawBody = req.HTTPBody;
        int mode = __atomic_load_n(&gSubPlaybackMode, __ATOMIC_ACQUIRE);
        if (!rawBody.length) {
            x910_diag("[%s] subReq mode=%d body=0 stream=%d qGuid=%lu md=%d amd=%d imd=%d sig=%d sf=%d",
                      gProcName, mode, req.HTTPBodyStream != nil ? 1 : 0, (unsigned long)qGuidLen,
                      hasMd ? 1 : 0, hasAmd ? 1 : 0, hasImd ? 1 : 0, hasSig ? 1 : 0, hasSf ? 1 : 0);
            objc_setAssociatedObject(req, &kSubPatchedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            return req;
        }

        const uint8_t *rb = (const uint8_t *)rawBody.bytes;
        BOOL wasGzip = (rawBody.length >= 2 && rb[0] == 0x1f && rb[1] == 0x8b);
        NSData *plainBody = wasGzip ? x910_gunzip_data(rawBody) : rawBody;
        if (!plainBody.length) {
            x910_diag("[%s] subReq mode=%d gunzip_fail raw=%lu md=%d amd=%d",
                      gProcName, mode, (unsigned long)rawBody.length, hasMd ? 1 : 0, hasAmd ? 1 : 0);
            objc_setAssociatedObject(req, &kSubPatchedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            return req;
        }

        const uint8_t *pb = (const uint8_t *)plainBody.bytes;
        NSUInteger firstNonWs = 0;
        while (firstNonWs < plainBody.length && (pb[firstNonWs] == ' ' || pb[firstNonWs] == '\t' || pb[firstNonWs] == '\r' || pb[firstNonWs] == '\n')) {
            firstNonWs++;
        }
        BOOL looksJson = (firstNonWs < plainBody.length && pb[firstNonWs] == '{');
        BOOL isJson = NO;
        NSPropertyListFormat plistFmt = NSPropertyListXMLFormat_v1_0;
        id parsed = nil;
        if (looksJson) {
            parsed = [NSJSONSerialization JSONObjectWithData:plainBody options:NSJSONReadingMutableContainers error:nil];
            if ([parsed isKindOfClass:NSMutableDictionary.class]) isJson = YES;
        }
        if (![parsed isKindOfClass:NSMutableDictionary.class]) {
            parsed = [NSPropertyListSerialization propertyListWithData:plainBody
                                                               options:NSPropertyListMutableContainersAndLeaves
                                                                format:&plistFmt
                                                                 error:nil];
            if ([parsed isKindOfClass:NSMutableDictionary.class]) isJson = NO;
        }
        if (![parsed isKindOfClass:NSMutableDictionary.class] && !looksJson) {
            parsed = [NSJSONSerialization JSONObjectWithData:plainBody options:NSJSONReadingMutableContainers error:nil];
            if ([parsed isKindOfClass:NSMutableDictionary.class]) isJson = YES;
        }

        const char *fmtName = isJson ? "json" : (plistFmt == NSPropertyListBinaryFormat_v1_0 ? "bplist" : "xml");
        if (![parsed isKindOfClass:NSMutableDictionary.class]) {
            x910_diag("[%s] subReq mode=%d unparsed gz=%d raw=%lu plain=%lu md=%d amd=%d sig=%d",
                      gProcName, mode, wasGzip ? 1 : 0, (unsigned long)rawBody.length, (unsigned long)plainBody.length,
                      hasMd ? 1 : 0, hasAmd ? 1 : 0, hasSig ? 1 : 0);
            objc_setAssociatedObject(req, &kSubPatchedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            return req;
        }

        NSMutableDictionary *mdict = (NSMutableDictionary *)parsed;
        NSArray<NSString *> *sortedKeys = [[mdict allKeys] sortedArrayUsingSelector:@selector(compare:)];
        NSMutableString *ks1 = [NSMutableString string];
        NSMutableString *ks2 = [NSMutableString string];
        for (id k in sortedKeys) {
            if (![k isKindOfClass:NSString.class]) continue;
            NSString *ks = (NSString *)k;
            id v = mdict[ks];
            NSString *tag = nil;
            if ([v isKindOfClass:NSString.class]) {
                tag = [NSString stringWithFormat:@"%@:s%lu", ks, (unsigned long)[(NSString *)v length]];
            } else if ([v isKindOfClass:NSData.class]) {
                tag = [NSString stringWithFormat:@"%@:d%lu", ks, (unsigned long)[(NSData *)v length]];
            } else if ([v isKindOfClass:NSNumber.class]) {
                tag = [NSString stringWithFormat:@"%@:n", ks];
            } else if ([v isKindOfClass:NSArray.class]) {
                tag = [NSString stringWithFormat:@"%@:a%lu", ks, (unsigned long)[(NSArray *)v count]];
            } else if ([v isKindOfClass:NSDictionary.class]) {
                tag = [NSString stringWithFormat:@"%@:m%lu", ks, (unsigned long)[(NSDictionary *)v count]];
            } else {
                tag = [NSString stringWithFormat:@"%@:o", ks];
            }
            if (ks1.length < 150) {
                if (ks1.length > 0) [ks1 appendString:@","];
                [ks1 appendString:tag];
            } else if (ks2.length < 160) {
                if (ks2.length > 0) [ks2 appendString:@","];
                [ks2 appendString:tag];
            }
        }
        x910_diag("[%s] subReq mode=%d fmt=%s gz=%d raw=%lu plain=%lu qGuid=%lu md=%d amd=%d imd=%d sig=%d sf=%d",
                  gProcName, mode, fmtName, wasGzip ? 1 : 0, (unsigned long)rawBody.length, (unsigned long)plainBody.length,
                  (unsigned long)qGuidLen, hasMd ? 1 : 0, hasAmd ? 1 : 0, hasImd ? 1 : 0, hasSig ? 1 : 0, hasSf ? 1 : 0);
        if (ks1.length > 0) x910_diag("[%s] subKeys1=%s", gProcName, ks1.UTF8String ?: "");
        if (ks2.length > 0) x910_diag("[%s] subKeys2=%s", gProcName, ks2.UTF8String ?: "");

        // Always align X-Apple-AMD / X-Apple-AMD-M to the exact 40-hex guid in body/URL/device.
        // In mode >= 1, also attach X-Apple-MD / X-Apple-MD-M if missing.
        (void)hdrDsid;
        char hwHex[48] = {};
        id bodyGuid = mdict[@"guid"];
        if ([bodyGuid isKindOfClass:NSString.class] && [(NSString *)bodyGuid length] > 0) {
            char cand[48] = {};
            if (x910_sanitize_hex_guid([(NSString *)bodyGuid UTF8String], cand, sizeof(cand)) && strlen(cand) == 40) {
                strlcpy(hwHex, cand, sizeof(hwHex));
            }
        }
        if (hwHex[0] == '\0') {
            (void)x910_url_has_40hex_guid(u, hwHex, sizeof(hwHex));
        }
        if (hwHex[0] == '\0') {
            (void)x910_ic_device_guid_40hex(hwHex, sizeof(hwHex));
        }
        NSMutableURLRequest *mreq = [req mutableCopy];
        BOOL amd40Set = NO;
        BOOL md40Set = NO;
        if (strlen(hwHex) == 40) {
            char storePath[96];
            snprintf(storePath, sizeof(storePath), "/store?hw=%s", hwHex);
            NSDictionary *amdDict = x910_ani_get(storePath, NULL);
            NSString *amdOtp = [amdDict[@"X-Apple-AMD"] isKindOfClass:NSString.class] ? amdDict[@"X-Apple-AMD"] : nil;
            NSString *amdMid = [amdDict[@"X-Apple-AMD-M"] isKindOfClass:NSString.class] ? amdDict[@"X-Apple-AMD-M"] : nil;
            if (amdOtp.length > 0 && amdMid.length > 0) {
                [mreq setValue:amdOtp forHTTPHeaderField:@"X-Apple-AMD"];
                [mreq setValue:amdMid forHTTPHeaderField:@"X-Apple-AMD-M"];
                amd40Set = YES;
                if (mode >= 1 && !hasMd) {
                    [mreq setValue:amdOtp forHTTPHeaderField:@"X-Apple-MD"];
                    [mreq setValue:amdMid forHTTPHeaderField:@"X-Apple-MD-M"];
                    md40Set = YES;
                }
            }
        }
        objc_setAssociatedObject(mreq, &kSubPatchedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        x910_diag("[%s] subReq patched mode=%d amd40=%d md40=%d hwLen=%zu",
                  gProcName, mode, amd40Set ? 1 : 0, md40Set ? 1 : 0, strlen(hwHex));
        return mreq;
    } @catch (NSException *ex) {
        x910_diag("[%s] subReq exc=%s", gProcName, ex.name.UTF8String ?: "exc");
    }
    return req;
}

static NSURLRequest *x910_inspect_or_patch_buy(NSURLRequest *req);

static NSURLRequest *x910_transform_store_req(NSURLRequest *req) {
    if (![req isKindOfClass:NSURLRequest.class]) return req;
    NSURLRequest *r = x910_rewrite_auth_native(req);
    if (!strcmp(gProcName, "appstored") || !strcmp(gProcName, "itunesstored")) {
        r = x910_inspect_or_patch_buy(r);
    }
    r = x910_inspect_or_patch_subplayback(r);
    return r;
}

static id x910_ns_data_task_auth(id self, SEL _cmd, NSURLRequest *req) {
    NSURLRequest *eff = req;
    if (tInNsDataTask == 0 && [req isKindOfClass:NSURLRequest.class]) {
        tInNsDataTask++;
        eff = x910_transform_store_req(req);
        id res = gOrigNsDataTask ? ((id (*)(id, SEL, NSURLRequest *))gOrigNsDataTask)(self, _cmd, eff) : nil;
        tInNsDataTask--;
        return res;
    }
    return gOrigNsDataTask ? ((id (*)(id, SEL, NSURLRequest *))gOrigNsDataTask)(self, _cmd, eff) : nil;
}

static id x910_ns_data_task_comp(id self, SEL _cmd, NSURLRequest *req, id comp) {
    NSURLRequest *eff = req;
    if (tInNsDataTask == 0 && [req isKindOfClass:NSURLRequest.class]) {
        tInNsDataTask++;
        eff = x910_transform_store_req(req);
        id res = gOrigNsDataTaskComp ? ((id (*)(id, SEL, NSURLRequest *, id))gOrigNsDataTaskComp)(self, _cmd, eff, comp) : nil;
        tInNsDataTask--;
        return res;
    }
    return gOrigNsDataTaskComp ? ((id (*)(id, SEL, NSURLRequest *, id))gOrigNsDataTaskComp)(self, _cmd, eff, comp) : nil;
}

static id x910_ic_create_task(id self, SEL _cmd, id icReq, id session) {
    @try {
        SEL getSel = sel_registerName("currentURLRequest");
        SEL setSel = sel_registerName("setCurrentURLRequest:");
        if (icReq && [icReq respondsToSelector:getSel] && [icReq respondsToSelector:setSel]) {
            id cur = ((id (*)(id, SEL))objc_msgSend)(icReq, getSel);
            if ([cur isKindOfClass:NSURLRequest.class]) {
                NSURLRequest *patched = x910_inspect_or_patch_subplayback((NSURLRequest *)cur);
                if (patched && patched != cur) {
                    ((void (*)(id, SEL, id))objc_msgSend)(icReq, setSel, patched);
                }
            }
        }
    } @catch (NSException *ex) {}
    return gOrigIcCreateTask ? ((id (*)(id, SEL, id, id))gOrigIcCreateTask)(self, _cmd, icReq, session) : nil;
}

static NSURLRequest *x910_inspect_or_patch_buy(NSURLRequest *req) {
    @try {
        NSURL *u = req.URL;
        if (!u || ![u.path hasSuffix:@"/buyProduct"]) return req;
        if ([objc_getAssociatedObject(req, &kBuyPatchedKey) boolValue]) return req;
        NSData *body = req.HTTPBody;
        NSDictionary *hdrs = req.allHTTPHeaderFields ?: @{};
        BOOL hasMd = (x910_dict_get_ci(hdrs, @"X-Apple-MD") != nil);
        BOOL hasAmd = (x910_dict_get_ci(hdrs, @"X-Apple-AMD") != nil);
        int forceAni = __atomic_load_n(&gForceAnisetteKbsync, __ATOMIC_ACQUIRE);
        if (!body.length) {
            x910_diag("[%s] buyReq force=%d body=0 md=%d amd=%d", gProcName, forceAni, hasMd ? 1 : 0, hasAmd ? 1 : 0);
            return req;
        }
        NSPropertyListFormat fmt = NSPropertyListXMLFormat_v1_0;
        id parsed = [NSPropertyListSerialization propertyListWithData:body
                                                              options:NSPropertyListMutableContainersAndLeaves
                                                               format:&fmt
                                                                error:nil];
        if (![parsed isKindOfClass:NSMutableDictionary.class]) {
            x910_diag("[%s] buyReq force=%d nonplist=%lu md=%d amd=%d",
                      gProcName, forceAni, (unsigned long)body.length, hasMd ? 1 : 0, hasAmd ? 1 : 0);
            return req;
        }
        NSMutableDictionary *mplist = (NSMutableDictionary *)parsed;
        id kbVal = mplist[@"kbsync"];
        BOOL kbIsData = [kbVal isKindOfClass:NSData.class];
        const char *kbCls = [kbVal isKindOfClass:NSString.class] ? "str" : (kbIsData ? "data" : "nil");
        NSUInteger kbLen = kbIsData ? [(NSData *)kbVal length]
                         : ([kbVal isKindOfClass:NSString.class] ? [(NSString *)kbVal length] : 0UL);
        id guidVal = mplist[@"guid"];
        NSUInteger guidLen = [guidVal isKindOfClass:NSString.class] ? [(NSString *)guidVal length] : 0UL;
        NSURLComponents *comps = [NSURLComponents componentsWithURL:u resolvingAgainstBaseURL:NO];
        NSUInteger qGuidLen = 0;
        for (NSURLQueryItem *qi in comps.queryItems) {
            if ([qi.name.lowercaseString isEqualToString:@"guid"]) {
                qGuidLen = qi.value.length;
                break;
            }
        }
        NSArray<NSString *> *sortedKeys = [[mplist allKeys] sortedArrayUsingSelector:@selector(compare:)];
        NSMutableString *keyList1 = [NSMutableString string];
        NSMutableString *keyList2 = [NSMutableString string];
        for (id k in sortedKeys) {
            if ([k isKindOfClass:NSString.class]) {
                NSString *ks = (NSString *)k;
                if (keyList1.length < 100) {
                    if (keyList1.length > 0) [keyList1 appendString:@","];
                    [keyList1 appendString:ks];
                } else if (keyList2.length < 160) {
                    if (keyList2.length > 0) [keyList2 appendString:@","];
                    [keyList2 appendString:ks];
                }
            }
        }
        x910_diag("[%s] buyReq force=%d kb=%lu(%s) guid=%lu qGuid=%lu md=%d amd=%d keys=%s",
                  gProcName, forceAni, (unsigned long)kbLen, kbCls, (unsigned long)guidLen,
                  (unsigned long)qGuidLen, hasMd ? 1 : 0, hasAmd ? 1 : 0, keyList1.UTF8String ?: "");
        if (keyList2.length > 0) {
            x910_diag("[%s] buyKeys2=%s", gProcName, keyList2.UTF8String ?: "");
        }
        if (kbLen == 0 || forceAni != 0) {
            uint64_t dsid = x910_resolve_active_store_dsid(nil);
            NSDictionary *d = x910_fetch_ani_kbsync_dict(dsid);
            NSString *b64 = [d[@"kbsync"] isKindOfClass:NSString.class] ? d[@"kbsync"] : nil;
            NSString *aniGuid = [d[@"guid"] isKindOfClass:NSString.class] ? d[@"guid"] : nil;
            NSData *pkt = b64.length ? [[NSData alloc] initWithBase64EncodedString:b64 options:0] : nil;
            if (pkt.length >= 64 && b64.length >= 88 && aniGuid.length == 12) {
                mplist[@"kbsync"] = kbIsData ? (id)pkt : (id)b64;
                mplist[@"guid"] = aniGuid;
                NSData *xmlData = [NSPropertyListSerialization dataWithPropertyList:mplist
                                                                             format:NSPropertyListXMLFormat_v1_0
                                                                            options:0
                                                                              error:nil];
                if (xmlData.length > 0) {
                    NSMutableURLRequest *mreq = [req mutableCopy];
                    mreq.HTTPBody = xmlData;
                    [mreq setValue:[NSString stringWithFormat:@"%lu", (unsigned long)xmlData.length]
                forHTTPHeaderField:@"Content-Length"];
                    BOOL urlGuidPatched = NO;
                    if (comps && comps.queryItems.count > 0) {
                        NSMutableArray<NSURLQueryItem *> *qis = [NSMutableArray arrayWithCapacity:comps.queryItems.count];
                        for (NSURLQueryItem *qi in comps.queryItems) {
                            if ([qi.name.lowercaseString isEqualToString:@"guid"]) {
                                [qis addObject:[NSURLQueryItem queryItemWithName:qi.name value:aniGuid]];
                                urlGuidPatched = YES;
                            } else {
                                [qis addObject:qi];
                            }
                        }
                        if (urlGuidPatched) {
                            comps.queryItems = qis;
                            if (comps.URL) mreq.URL = comps.URL;
                        }
                    }
                    objc_setAssociatedObject(mreq, &kBuyPatchedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
                    x910_diag("[%s] buyReq patched ani kbCls=%s guidLen=%lu urlGuid=%d",
                              gProcName, kbIsData ? "data" : "str", (unsigned long)aniGuid.length,
                              urlGuidPatched ? 1 : 0);
                    return mreq;
                }
            }
        }
        objc_setAssociatedObject(req, &kBuyPatchedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    } @catch (NSException *ex) {}
    return req;
}

static void x910_ams_sess_create(id self, SEL _cmd, id req, unsigned long long sp, id act, id h1, id h2) {
    id eff = [req isKindOfClass:NSURLRequest.class] ? x910_transform_store_req((NSURLRequest *)req) : req;
    if (gOrigAmsSessCreate) {
        ((void (*)(id, SEL, id, unsigned long long, id, id, id))gOrigAmsSessCreate)(self, _cmd, eff, sp, act, h1, h2);
    }
}

extern "C" void x910_install_store_hooks(void) {
    if (gRoles & kRoleMescal) {
        x910_swizzle_name("AMSMescal", YES, "signaturePromiseFromData:type:bag:", (IMP)x910_mescal_promise, &gOrigMescalPromise, &gHookMescalPromise);
        x910_swizzle_name("AMSMescalSession", NO, "signData:bag:error:", (IMP)x910_mescal_sess_sign, &gOrigMescalSessSign, &gHookMescalSessSign);
        x910_swizzle_name("AMSMescalSession", NO, "signData:bag:", (IMP)x910_mescal_sess_sign_bag, &gOrigMescalSessSignBag, &gHookMescalSessSignBag);
        x910_swizzle_name("AMSMescalFairPlay", NO, "initWithMescalType:logKey:error:", (IMP)x910_mescal_fp_init, &gOrigMescalFpInit, &gHookMescalFpInit);
        x910_swizzle_name("AMSMescalFairPlay", NO, "isComplete", (IMP)x910_mescal_fp_complete, &gOrigMescalFpComplete, &gHookMescalFpComplete);
        x910_swizzle_name("AMSMescalFairPlay", NO, "signData:error:", (IMP)x910_mescal_fp_sign, &gOrigMescalFpSign, &gHookMescalFpSign);
        x910_swizzle_name("NSPPrivateAccessTokenFetcher", NO, "fetchTokenWithQueue:completionHandler:", (IMP)x910_pat_fetch, &gOrigPatFetch, &gHookPatFetch);
        x910_swizzle_name("ACAccount", NO, "ams_storefront", (IMP)x910_ams_storefront, &gOrigAmsStorefront, &gHookAmsStorefront);
        x910_swizzle_name("ACAccount", NO, "ams_storefrontForMediaType:", (IMP)x910_ams_storefront_media, &gOrigAmsStorefrontMedia, &gHookAmsStorefrontMedia);
        x910_swizzle_name("SSVFairPlaySAPSession", NO, "signatureWithData:error:", (IMP)x910_ssv_sig_err, &gOrigSsvSigErr, &gHookSsvSigErr);
        x910_swizzle_name("SSVFairPlaySAPSession", NO, "_signData:error:", (IMP)x910_ssv_isig_err, &gOrigSsvISigErr, &gHookSsvISigErr);
        x910_swizzle_name("SSVFairPlaySAPSession", NO, "signData:completionBlock:", (IMP)x910_ssv_sign_comp, &gOrigSsvSignComp, &gHookSsvSignComp);
        x910_swizzle_name("SSVFairPlaySAPSession", NO, "primed", (IMP)x910_ssv_primed, &gOrigSsvPrimed, &gHookSsvPrimed);
        x910_swizzle_name("ICSAPSession", NO, "signData:withCompletionHandler:", (IMP)x910_ic_sap_sign, &gOrigIcSapSign, &gHookIcSapSign);
        x910_swizzle_name("ICFairPlaySAPContext", NO, "signData:returningSignatureData:error:", (IMP)x910_ic_fpctx_sign, &gOrigIcFpCtxSign, &gHookIcFpCtxSign);
        x910_swizzle_name("ICStoreURLRequest", NO, "_getSignatureDataForRequest:urlBag:completionHandler:", (IMP)x910_ic_get_sig, &gOrigIcGetSig, &gHookIcGetSig);
    }
    if (gRoles & kRoleAnisette) {
        x910_swizzle_name("AMSAnisette", YES, "_headersForRequest:account:type:", (IMP)x910_ams_ani_hdrs, &gOrigAmsAniHdrs, &gHookAmsAniHdrs);
        x910_swizzle_name("AMSAnisette", YES, "_handleActionName:actionData:account:type:bag:", (IMP)x910_ams_ani_action, &gOrigAmsAniAction, &gHookAmsAniAction);
        x910_swizzle_name("AMSAnisette", YES, "_eraseProvisioningForType:account:", (IMP)x910_ams_ani_erase, &gOrigAmsAniErase, &gHookAmsAniErase);
        x910_swizzle_name("AMSAnisette", YES, "_syncMachineWithActionData:type:account:bag:", (IMP)x910_ams_ani_sync, &gOrigAmsAniSync, &gHookAmsAniSync);
        x910_swizzle_name("AMSAnisetteProvisionTask", NO, "_startProvisioningWithOutputSessionID:error:", (IMP)x910_ams_prov_start, &gOrigAmsProvStart, &gHookAmsProvStart);
        x910_swizzle_name("AMSAnisetteProvisionTask", NO, "_processFinishProvisioningResult:sessionID:error:", (IMP)x910_ams_prov_finish, &gOrigAmsProvFinish, &gHookAmsProvFinish);
        x910_swizzle_name("ICADIUtilities", YES, "generateMachineDataForAccountID:returningMachineIDData:otpData:error:",
                          (IMP)x910_ic_adi_gen, &gOrigIcAdiGen, &gHookIcAdiGen);
        x910_swizzle_name("ICADIProvisionSession", NO, "initWithAccountID:", (IMP)x910_ic_prov_init, &gOrigIcProvInit, &gHookIcProvInit);
        x910_swizzle_name("ICADIProvisionSession", NO, "startWithServerActionData:returningClientData:error:",
                          (IMP)x910_ic_prov_start, &gOrigIcProvStart, &gHookIcProvStart);
        x910_swizzle_name("ICADIProvisionSession", NO, "endWithMessageData:transportKey:error:",
                          (IMP)x910_ic_prov_end, &gOrigIcProvEnd, &gHookIcProvEnd);
        x910_swizzle_name("ICMachineDataActionHandler", NO,
                          "processAction:data:withRequestContext:version:withCompletionHandler:",
                          (IMP)x910_ic_md_action, &gOrigIcMdAction, &gHookIcMdAction);
        x910_swizzle_name("ICMachineDataSyncOperation", NO, "execute",
                          (IMP)x910_ic_md_sync_exec, &gOrigIcMdSyncExec, &gHookIcMdSyncExec);
    }
    if (gRoles & kRoleStoreAuth) {
        Class bv = objc_getClass("AMSBagValue");
        Class fbv = objc_getClass("AMSBagFailingDataSource");
        if (bv && !gBagValueClass) {
            Method fm = class_getClassMethod(bv, sel_registerName("frozenBagValueWithKey:value:valueType:"));
            if (fm) { gBagValueClass = bv; gFrozenBagImp = method_getImplementation(fm); }
        }
        if (fbv) gFailingBagValueClass = fbv;
        x910_swizzle_name("ISAMSBagShim", NO, "arrayForKey:", (IMP)x910_bag_array, &gOrigBagArray, &gHookBagArray);
        x910_swizzle_name("ISAMSBagShim", NO, "bagValueForKey:valueType:", (IMP)x910_bag_val, &gOrigBagValue, &gHookBagValue);
        x910_swizzle_name("AMSUserAgent", NO, "_iOSComponentFairPlayDeviceType", (IMP)x910_store_ret_nil, NULL, &gHookFpUA);
        x910_swizzle_name("AMSUserAgent", NO, "_sharedComponentFairPlayDeviceType", (IMP)x910_store_ret_nil, NULL, &gHookFpUAShared);
        x910_swizzle_name("AMSDefaults", YES, "enableRemoteSecuritySigning", (IMP)x910_store_ret_no, NULL, &gHookNoRemDef);
        x910_swizzle_name("AMSURLRequestEncoder", NO, "enableRemoteSecuritySigning", (IMP)x910_store_ret_no, NULL, &gHookNoRemEnc);
        x910_swizzle_name("AMSDefaults", YES, "reversePushEnabled", (IMP)x910_store_rp_disabled, NULL, &gHookRpDef);
        x910_swizzle_name("AMSURLProtocolHandler", NO, "shouldEnableReversePushForTask:", (IMP)x910_should_enable_rp, &gOrigShouldRp, &gHookShouldRp);

        x910_swizzle_name("AMSDevice", YES, "hardwarePlatform", (IMP)x910_dev_hw_plat, &gOrigDevHwPlat, &gHookDevHwPlat);
        x910_swizzle_name("ICDeviceInfo", NO, "hardwarePlatform", (IMP)x910_ic_dev_hw_plat, &gOrigIcDevHwPlat, &gHookIcDevHwPlat);
        x910_swizzle_name("AMSKeybag", NO, "keybagSyncDataWithAccountID:transactionType:error:", (IMP)x910_kb_acct, &gOrigKbAcct, &gHookKbAcct);
        x910_swizzle_name("AMSKeybag", NO, "keybagSyncData:transactionType:outError:", (IMP)x910_kb_leg, &gOrigKbLeg, &gHookKbLeg);
        x910_swizzle_name("AMSKeybag", NO, "keybagSyncDataWithAccountID:transactionType:errorForSwift:", (IMP)x910_kb_swift, &gOrigKbSwift, &gHookKbSwift);
        x910_swizzle_name("AMSKeybag", NO, "kybsyncData:transationType:error:", (IMP)x910_kb_typo, &gOrigKbTypo, &gHookKbTypo);
        x910_swizzle_name("AMSKeybag", NO, "importKeybagWithData:error:", (IMP)x910_kb_imp, &gOrigKbImp, &gHookKbImp);
        x910_swizzle_name("AMSKeybag", NO, "importKeybagData:outError:", (IMP)x910_kb_imp_leg, &gOrigKbImpLeg, &gHookKbImpLeg);
        x910_swizzle_name("AMSKeybag", NO, "importDiversityBagWithData:error:", (IMP)x910_kb_imp_div, &gOrigKbImpDiv, &gHookKbImpDiv);
        x910_swizzle_name("SSVFairPlaySubscriptionController", NO,
                          "generateSubscriptionBagRequestWithAccountUniqueIdentifier:transactionType:machineIDData:returningSubscriptionBagData:error:",
                          (IMP)x910_ssv_gen_bag, &gOrigSsvGenBag, &gHookSsvGenBag);
        x910_swizzle_name("SSVFairPlaySubscriptionController", NO,
                          "importSubscriptionKeyBagData:returningError:",
                          (IMP)x910_ssv_imp1, &gOrigSsvImp1, &gHookSsvImp1);
        x910_swizzle_name("SSVFairPlaySubscriptionController", NO,
                          "importSubscriptionKeyBagData:leaseInfoData:returningError:",
                          (IMP)x910_ssv_imp2, &gOrigSsvImp2, &gHookSsvImp2);
        x910_swizzle_name("AMSPurchaseRequestEncoder", NO, "encodeRequest", (IMP)x910_purch_encode, &gOrigPurchEncode, &gHookPurchEncode);
        x910_swizzle_name("AMSPurchaseProtocolHandler", NO,
                          "handleCompletionWithTask:metrics:decodedObject:completionHandler:",
                          (IMP)x910_purch_proto_comp, &gOrigPurchProtoComp, &gHookPurchProtoComp);
        x910_swizzle_name("ASDPurchaseManager", NO, "startPurchase:withResultHandler:", (IMP)x910_asd_start_purch, &gOrigAsdStartPurch, &gHookAsdStartPurch);
        x910_swizzle_name("ICMusicSubscriptionFairPlayController", NO,
                          "generateSubscriptionBagRequestWithAccountUniqueIdentifier:transactionType:machineIDData:completionHandler:",
                          (IMP)x910_ic_fp_gen_bag, &gOrigIcFpGenBag, &gHookIcFpGenBag);
        x910_swizzle_name("ICMusicSubscriptionFairPlayController", NO,
                          "generateSubscriptionLeaseRequestWithAccountUniqueID:transactionType:certificateData:assetIDData:completionHandler:",
                          (IMP)x910_ic_fp_gen_lease, &gOrigIcFpGenLease, &gHookIcFpGenLease);
        x910_swizzle_name("ICMusicSubscriptionFairPlayController", NO,
                          "importSubscriptionKeyBagData:completionHandler:",
                          (IMP)x910_ic_fp_imp1, &gOrigIcFpImp1, &gHookIcFpImp1);
        x910_swizzle_name("ICMusicSubscriptionFairPlayController", NO,
                          "importSubscriptionKeyBagData:leaseInfoData:completionHandler:",
                          (IMP)x910_ic_fp_imp2, &gOrigIcFpImp2, &gHookIcFpImp2);
        x910_swizzle_name("ICMusicSubscriptionPlaybackResponse", NO,
                          "initWithResponseDictionary:requestDate:urlBag:",
                          (IMP)x910_ic_sub_resp_init, &gOrigIcSubRespInit, &gHookIcSubRespInit);
        x910_swizzle_name("AVContentKeyRequest", NO,
                          "makeStreamingContentKeyRequestDataForApp:contentIdentifier:options:completionHandler:",
                          (IMP)x910_av_key_spc, &gOrigAvKeySpc, &gHookAvKeySpc);
        x910_swizzle_name("AVContentKeyRequest", NO,
                          "processContentKeyResponseError:",
                          (IMP)x910_av_key_resp_err, &gOrigAvKeyRespErr, &gHookAvKeyRespErr);

        if (!strcmp(gProcName, "accountsd") || !strcmp(gProcName, "amsaccountsd") || !strcmp(gProcName, "appstored") ||
            !strcmp(gProcName, "itunesstored") || !strcmp(gProcName, "Music") || !strcmp(gProcName, "itunescloudd") ||
            !strcmp(gProcName, "mediaplaybackd") || !strcmp(gProcName, "musicd")) {
            x910_swizzle_name("NSURLSession", NO, "dataTaskWithRequest:", (IMP)x910_ns_data_task_auth, &gOrigNsDataTask, &gHookNsDataTask);
            x910_swizzle_name("NSURLSession", NO, "dataTaskWithRequest:completionHandler:", (IMP)x910_ns_data_task_comp, &gOrigNsDataTaskComp, &gHookNsDataTaskComp);
            x910_swizzle_name("ICURLSession", NO, "_createURLSessionTaskForRequest:usingSession:", (IMP)x910_ic_create_task, &gOrigIcCreateTask, &gHookIcCreateTask);
            x910_swizzle_name("AMSURLSession", NO,
                              "createDataTaskWithRequest:signpostID:activity:dataTaskCreationCompletionHandler:requestCompletionHandler:",
                              (IMP)x910_ams_sess_create, &gOrigAmsSessCreate, &gHookAmsSessCreate);
        }
    }
}
