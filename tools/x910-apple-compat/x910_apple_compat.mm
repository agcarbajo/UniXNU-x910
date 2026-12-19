// SPDX-License-Identifier: MIT
// libx910-apple-compat.dylib -- SM-X910 iPadOS 27.0.1 (24A446) Apple Services compatibility layer.

#import "x910_compat_core.h"
#include <arpa/inet.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <netinet/in.h>
#include <poll.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

unsigned gRoles = kRoleNone;
char gProcName[64] = "unknown";
os_unfair_lock gLock = OS_UNFAIR_LOCK_INIT;
os_log_t gLog = NULL;

static volatile uint32_t gImageEpoch = 0;
static volatile int gInRegisterAddImage = 0;
static volatile int gLateRetryArmed = 0;
static volatile int32_t gDiagInFlight = 0;
static _Thread_local int tInBundleRehook = 0;
static _Thread_local int tInDiagPost = 0;
static id gTestInAppCtx = nil;
static id gTestInAppCtrl = nil;
static dispatch_source_t gTestPollTimer = nil;

static void x910_install_all_hooks(void);

static volatile int gTestBootState = 0; // 0=unknown, 1=test, -1=daily
static volatile int gTestBootTries = 0;
static volatile int64_t gTestBootLastSec = 0;

static bool x910_probe_loopback_port_open(uint16_t port, int timeoutMs) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return false;
    int fl = fcntl(fd, F_GETFL, 0);
    if (fl >= 0) (void)fcntl(fd, F_SETFL, fl | O_NONBLOCK);
    struct sockaddr_in a = {};
    a.sin_len = sizeof(a);
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    a.sin_port = htons(port);
    int rc = connect(fd, (struct sockaddr *)&a, sizeof(a));
    bool ok = false;
    if (rc == 0) {
        ok = true;
    } else if (errno == EINPROGRESS) {
        struct pollfd pfd = {.fd = fd, .events = POLLOUT, .revents = 0};
        if (poll(&pfd, 1, timeoutMs) > 0 && (pfd.revents & POLLOUT)) {
            int soErr = 0;
            socklen_t sl = sizeof(soErr);
            if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &soErr, &sl) == 0 && soErr == 0) {
                ok = true;
            }
        }
    }
    close(fd);
    return ok;
}

extern "C" BOOL x910_is_test_boot(void) {
    int st = __atomic_load_n(&gTestBootState, __ATOMIC_ACQUIRE);
    if (st == 1) return YES;
    if (st == -1) return NO;

    char args[2048] = {};
    size_t len = sizeof(args) - 1;
    if (sysctlbyname("kern.bootargs", args, &len, NULL, 0) == 0) {
        int val = (strstr(args, "x910-loader-misc=1") != NULL) ? 1 : -1;
        __atomic_store_n(&gTestBootState, val, __ATOMIC_RELEASE);
        return val == 1;
    }

    int64_t now = (int64_t)time(NULL);
    int64_t prev = __atomic_load_n(&gTestBootLastSec, __ATOMIC_RELAXED);
    if (prev > 0 && (now - prev) < 2) return NO;
    __atomic_store_n(&gTestBootLastSec, now, __ATOMIC_RELAXED);

    if (x910_probe_loopback_port_open(7912, 120)) {
        __atomic_store_n(&gTestBootState, 1, __ATOMIC_RELEASE);
        return YES;
    }
    int tries = __atomic_add_fetch(&gTestBootTries, 1, __ATOMIC_RELAXED);
    if (tries >= 8) {
        __atomic_store_n(&gTestBootState, -1, __ATOMIC_RELEASE);
    }
    return NO;
}

extern "C" void x910_diag(const char *fmt, ...) {
    if (!fmt) return;
    char msg[320];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    if (n <= 0) return;
    if (gLog) os_log(gLog, "%{public}s", msg);
    if (x910_is_test_boot() && tInDiagPost == 0 && n > 0) {
        if (__atomic_fetch_add(&gDiagInFlight, 1, __ATOMIC_RELAXED) < 32) {
            static dispatch_queue_t sDiagQ = nil;
            static dispatch_once_t sDiagOnce;
            dispatch_once(&sDiagOnce, ^{
                sDiagQ = dispatch_queue_create("org.unixnu.x910.diag.async", DISPATCH_QUEUE_SERIAL);
            });
            NSUInteger plen = (NSUInteger)(n < 240 ? n : 240);
            NSData *payload = [NSData dataWithBytes:msg length:plen];
            dispatch_async(sDiagQ, ^{
                tInDiagPost++;
                (void)x910_loopback_http(6969, "POST", "/diag", "text/plain", payload, 1, NULL);
                tInDiagPost--;
                __atomic_fetch_sub(&gDiagInFlight, 1, __ATOMIC_RELAXED);
            });
        } else {
            __atomic_fetch_sub(&gDiagInFlight, 1, __ATOMIC_RELAXED);
        }
    }
}

static void x910_setup_mesa_shader_cache(void) {
    if (getenv("MESA_SHADER_CACHE_DISABLE") != NULL) return;
    const char *existing = getenv("MESA_SHADER_CACHE_DIR");
    if (existing != NULL && strstr(existing, "/Containers/Data/") != NULL) return;
    const char *chome = getenv("CFFIXED_USER_HOME");
    if (!chome || strstr(chome, "/Containers/Data/") == NULL) {
        unsetenv("MESA_SHADER_CACHE_DIR");
        setenv("MESA_SHADER_CACHE_DISABLE", "true", 1);
        setenv("MESA_GLSL_CACHE_DISABLE", "true", 1);
        return;
    }
    char libDir[PATH_MAX], cachesDir[PATH_MAX], metalDir[PATH_MAX];
    if (snprintf(libDir, sizeof(libDir), "%s/Library", chome) >= (int)sizeof(libDir)) return;
    if (snprintf(cachesDir, sizeof(cachesDir), "%s/Library/Caches", chome) >= (int)sizeof(cachesDir)) return;
    if (snprintf(metalDir, sizeof(metalDir), "%s/Library/Caches/org.unixnu.metal", chome) >= (int)sizeof(metalDir)) return;
    (void)mkdir(libDir, 0700);
    (void)mkdir(cachesDir, 0700);
    (void)mkdir(metalDir, 0700);
    setenv("MESA_SHADER_CACHE_DIR", metalDir, 1);
}

// ---- NativeAdrenoMetal NBFunction.functionConstantsDictionary -> MTLFunctionConstantInternal ----
static IMP gOrigNbFuncConsts;
static BOOL gHookNbFuncConsts;

static id x910_nb_func_consts(id self, SEL _cmd) {
    if (!gOrigNbFuncConsts) return nil;
    static char kX910NbFcKey;
    id cached = objc_getAssociatedObject(self, &kX910NbFcKey);
    if (cached) {
        if (cached == (__bridge id)kCFBooleanFalse) {
            return ((id (*)(id, SEL))gOrigNbFuncConsts)(self, _cmd);
        }
        return cached;
    }
    id raw = ((id (*)(id, SEL))gOrigNbFuncConsts)(self, _cmd);
    if (![raw isKindOfClass:NSDictionary.class]) return raw;
    NSDictionary *dict = (NSDictionary *)raw;
    if (dict.count == 0) {
        objc_setAssociatedObject(self, &kX910NbFcKey, (__bridge id)kCFBooleanFalse, OBJC_ASSOCIATION_RETAIN);
        return dict;
    }
    static Class sBaseCls, sIntCls;
    static SEL sInitSel, sNameSel, sTypeSel, sIndexSel, sIsReqSel, sReqSel;
    static BOOL sReady = NO;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        sBaseCls = objc_getClass("MTLFunctionConstant");
        sIntCls = objc_getClass("MTLFunctionConstantInternal");
        sInitSel = sel_registerName("initWithName:type:index:required:");
        sNameSel = sel_registerName("name");
        sTypeSel = sel_registerName("type");
        sIndexSel = sel_registerName("index");
        sIsReqSel = sel_registerName("isRequired");
        sReqSel = sel_registerName("required");
        sReady = (sBaseCls != Nil && sIntCls != Nil && [sIntCls instancesRespondToSelector:sInitSel]);
    });
    if (!sReady) return dict;
    BOOL needsWrap = NO;
    for (id k in dict) {
        if (![dict[k] isKindOfClass:sBaseCls]) { needsWrap = YES; break; }
    }
    if (!needsWrap) {
        objc_setAssociatedObject(self, &kX910NbFcKey, (__bridge id)kCFBooleanFalse, OBJC_ASSOCIATION_RETAIN);
        return dict;
    }
    typedef id (*MtlFcInitFn)(__attribute__((ns_consumed)) id, SEL, NSString *, NSUInteger, NSUInteger, BOOL)
        __attribute__((ns_returns_retained));
    NSMutableDictionary *out = [NSMutableDictionary dictionaryWithCapacity:dict.count];
    for (id k in dict) {
        id v = dict[k];
        if ([v isKindOfClass:sBaseCls]) {
            out[k] = v;
            continue;
        }
        NSString *name = [v respondsToSelector:sNameSel] ? ((id (*)(id, SEL))objc_msgSend)(v, sNameSel) : nil;
        if (![name isKindOfClass:NSString.class]) name = [k isKindOfClass:NSString.class] ? (NSString *)k : @"";
        NSUInteger typ = [v respondsToSelector:sTypeSel] ? ((NSUInteger (*)(id, SEL))objc_msgSend)(v, sTypeSel) : 0;
        NSUInteger idx = [v respondsToSelector:sIndexSel] ? ((NSUInteger (*)(id, SEL))objc_msgSend)(v, sIndexSel) : 0;
        BOOL req = NO;
        if ([v respondsToSelector:sIsReqSel]) req = ((BOOL (*)(id, SEL))objc_msgSend)(v, sIsReqSel);
        else if ([v respondsToSelector:sReqSel]) req = ((BOOL (*)(id, SEL))objc_msgSend)(v, sReqSel);
        id alloced = ((id (*)(id, SEL))objc_msgSend)((id)sIntCls, sel_registerName("alloc"));
        id wrapped = alloced ? ((MtlFcInitFn)objc_msgSend)(alloced, sInitSel, name, typ, idx, req) : nil;
        out[k] = wrapped ?: v;
    }
    NSDictionary *imm = [out copy];
    objc_setAssociatedObject(self, &kX910NbFcKey, imm, OBJC_ASSOCIATION_RETAIN);
    return imm;
}

extern "C" NSData *x910_loopback_http(uint16_t port, const char *method, const char *path,
                                      const char *contentType, NSData *body, int timeoutSec, int *statusOut) {
    if (statusOut) *statusOut = 0;
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return nil;
    struct timeval tv = {timeoutSec, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    struct sockaddr_in addr = {};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons(port);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        close(fd);
        return nil;
    }

    char hdr[384];
    int hl = (body && body.length > 0)
        ? snprintf(hdr, sizeof(hdr),
                   "%s %s HTTP/1.1\r\nHost: 127.0.0.1:%u\r\nContent-Type: %s\r\nContent-Length: %lu\r\nConnection: close\r\n\r\n",
                   method, path, (unsigned)port, contentType ?: "application/octet-stream", (unsigned long)body.length)
        : snprintf(hdr, sizeof(hdr),
                   "%s %s HTTP/1.1\r\nHost: 127.0.0.1:%u\r\nConnection: close\r\n\r\n",
                   method, path, (unsigned)port);
    if (hl <= 0 || send(fd, hdr, (size_t)hl, 0) <= 0) {
        close(fd);
        return nil;
    }
    if (body && body.length > 0) {
        const uint8_t *p = (const uint8_t *)body.bytes;
        size_t rem = body.length;
        while (rem > 0) {
            ssize_t w = send(fd, p, rem, 0);
            if (w <= 0) { close(fd); return nil; }
            p += (size_t)w;
            rem -= (size_t)w;
        }
    }

    NSMutableData *resp = [NSMutableData data];
    char buf[2048];
    ssize_t n;
    while ((n = recv(fd, buf, sizeof(buf), 0)) > 0) {
        [resp appendBytes:buf length:(NSUInteger)n];
        if (resp.length > 262144) break;
    }
    close(fd);

    NSData *sep = [@"\r\n\r\n" dataUsingEncoding:NSASCIIStringEncoding];
    NSRange r = [resp rangeOfData:sep options:0 range:NSMakeRange(0, resp.length)];
    if (r.location == NSNotFound) return nil;

    NSString *first = [[NSString alloc] initWithBytes:resp.bytes length:MIN((NSUInteger)32, r.location) encoding:NSASCIIStringEncoding];
    int code = 0;
    if (first) sscanf(first.UTF8String, "HTTP/%*d.%*d %d", &code);
    if (statusOut) *statusOut = code;
    if (code != 200) return nil;
    return [resp subdataWithRange:NSMakeRange(NSMaxRange(r), resp.length - NSMaxRange(r))];
}

extern "C" NSData *x910_sapd_sign(NSData *payload) {
    if (!payload) return nil;
    int code = 0;
    NSData *sig = x910_loopback_http(8099, "POST", "/sign", "application/octet-stream", payload, 20, &code);
    return (sig && sig.length > 0) ? sig : nil;
}

extern "C" NSDictionary *x910_ani_get(const char *path, int *statusOut) {
    int code = 0;
    NSData *body = x910_loopback_http(6969, "GET", path, NULL, nil, 18, &code);
    if (statusOut) *statusOut = code;
    if (!body || body.length == 0) return nil;
    id obj = [NSJSONSerialization JSONObjectWithData:body options:0 error:nil];
    if ([obj isKindOfClass:NSDictionary.class] && [obj[@"ok"] boolValue]) return (NSDictionary *)obj;
    return nil;
}

extern "C" BOOL x910_url_is_gsa(NSString *urlStr) {
    if (![urlStr isKindOfClass:NSString.class] || !urlStr.length) return NO;
    NSURL *u = [NSURL URLWithString:urlStr];
    NSString *h = u.host.lowercaseString;
    return [u.scheme.lowercaseString isEqualToString:@"https"] &&
           ([h isEqualToString:@"gsa.apple.com"] || [h isEqualToString:@"gsas.apple.com"] || [h isEqualToString:@"idmsa.apple.com"]);
}

extern "C" BOOL x910_url_is_icloud(NSString *urlStr) {
    if (![urlStr isKindOfClass:NSString.class] || !urlStr.length) return NO;
    NSURL *u = [NSURL URLWithString:urlStr];
    NSString *h = u.host.lowercaseString;
    return [u.scheme.lowercaseString isEqualToString:@"https"] &&
           ([h isEqualToString:@"icloud.com"] || [h hasSuffix:@".icloud.com"]);
}

extern "C" BOOL x910_url_is_aa_token_exchange(NSString *urlStr) {
    if (![urlStr isKindOfClass:NSString.class] || !urlStr.length) return NO;
    NSURL *u = [NSURL URLWithString:urlStr];
    if (![u.host.lowercaseString isEqualToString:@"setup.icloud.com"]) return NO;
    NSString *p = u.path ?: @"";
    return [p hasPrefix:@"/setup/iosbuddy/loginDelegates"] ||
           [p hasPrefix:@"/setup/signin/v2/login"] ||
           [p hasPrefix:@"/setup/login_or_create_account"];
}

extern "C" void x910_dict_set_ci(NSMutableDictionary *dict, NSString *key, id val) {
    if (!dict || !key) return;
    NSMutableArray *dups = nil;
    for (id ek in dict) {
        if ([ek isKindOfClass:NSString.class] &&
            [(NSString *)ek caseInsensitiveCompare:key] == NSOrderedSame &&
            ![(NSString *)ek isEqualToString:key]) {
            if (!dups) dups = [NSMutableArray arrayWithCapacity:2];
            [dups addObject:ek];
        }
    }
    for (id dk in dups) [dict removeObjectForKey:dk];
    if (val) dict[key] = val;
}

extern "C" id x910_dict_get_ci(NSDictionary *dict, NSString *key) {
    if (!dict || !key) return nil;
    id direct = dict[key];
    if (direct) return direct;
    for (id ek in dict) {
        if ([ek isKindOfClass:NSString.class] && [(NSString *)ek caseInsensitiveCompare:key] == NSOrderedSame) {
            return dict[ek];
        }
    }
    return nil;
}

extern "C" BOOL x910_swizzle_cls(Class cls, BOOL isClassMethod, const char *selName,
                                 IMP replacement, IMP *origOut, BOOL *flag) {
    if (!cls || (flag && *flag)) return NO;
    Class target = isClassMethod ? object_getClass(cls) : cls;
    if (!target) return NO;
    SEL sel = sel_registerName(selName);
    Method m = class_getInstanceMethod(target, sel);
    if (!m) return NO;
    if (origOut) *origOut = method_getImplementation(m);
    const char *enc = method_getTypeEncoding(m);
    if (!class_addMethod(target, sel, replacement, enc)) {
        method_setImplementation(m, replacement);
    }
    if (flag) *flag = YES;
    return YES;
}

extern "C" BOOL x910_swizzle_name(const char *className, BOOL isClassMethod, const char *selName,
                                  IMP replacement, IMP *origOut, BOOL *flag) {
    if (!className || (flag && *flag)) return NO;
    Class cls = objc_getClass(className);
    if (!cls) return NO;
    return x910_swizzle_cls(cls, isClassMethod, selName, replacement, origOut, flag);
}

// ---- Software Keychain ACL Downgrade (__DATA,__interpose + ACDKeychain) ----
static uint32_t gKcLogCnt = 0;

static CFDictionaryRef x910_downgrade_attrs(CFDictionaryRef attrs) {
    if (!attrs) return NULL;
    if (CFDictionaryGetValue(attrs, kSecAttrAccessControl) != NULL) {
        CFMutableDictionaryRef copy = CFDictionaryCreateMutableCopy(kCFAllocatorDefault, 0, attrs);
        if (!copy) return NULL;
        CFDictionaryRemoveValue(copy, kSecAttrAccessControl);
        CFDictionarySetValue(copy, kSecAttrAccessible, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly);
        return copy;
    }
    CFTypeRef acc = CFDictionaryGetValue(attrs, kSecAttrAccessible);
    if (acc && CFGetTypeID(acc) == CFStringGetTypeID() &&
        CFEqual(acc, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly)) {
        CFMutableDictionaryRef copy = CFDictionaryCreateMutableCopy(kCFAllocatorDefault, 0, attrs);
        if (!copy) return NULL;
        CFDictionarySetValue(copy, kSecAttrAccessible, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly);
        return copy;
    }
    return NULL;
}

static id x910_downgrade_dict(id dict) {
    if (![dict isKindOfClass:NSDictionary.class]) return dict;
    CFDictionaryRef fixed = x910_downgrade_attrs((__bridge CFDictionaryRef)dict);
    return fixed ? CFBridgingRelease(fixed) : dict;
}

static id x910_downgrade_acc(id acc) {
    if ([acc isKindOfClass:NSString.class] &&
        CFEqual((__bridge CFTypeRef)acc, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly)) {
        return (__bridge id)kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly;
    }
    return acc;
}

static OSStatus x910_sec_item_add(CFDictionaryRef attributes, CFTypeRef *result) {
    if (gRoles & kRoleKeychain) {
        CFDictionaryRef fixed = x910_downgrade_attrs(attributes);
        if (fixed) {
            OSStatus st = SecItemAdd(fixed, result);
            CFRelease(fixed);
            if (__atomic_fetch_add(&gKcLogCnt, 1, __ATOMIC_RELAXED) < 6) {
                x910_diag("[%s] SecItemAdd downgrade st=%d", gProcName, (int)st);
            }
            return st;
        }
    }
    return SecItemAdd(attributes, result);
}

static OSStatus x910_sec_item_update(CFDictionaryRef query, CFDictionaryRef attributesToUpdate) {
    if (gRoles & kRoleKeychain) {
        CFDictionaryRef fixed = x910_downgrade_attrs(attributesToUpdate);
        if (fixed) {
            OSStatus st = SecItemUpdate(query, fixed);
            CFRelease(fixed);
            if (__atomic_fetch_add(&gKcLogCnt, 1, __ATOMIC_RELAXED) < 6) {
                x910_diag("[%s] SecItemUpdate downgrade st=%d", gProcName, (int)st);
            }
            return st;
        }
    }
    return SecItemUpdate(query, attributesToUpdate);
}

static uint32_t gKcKeygenLogCnt = 0;

static CFDictionaryRef x910_downgrade_subdict(CFDictionaryRef sub) {
    if (!sub || CFGetTypeID(sub) != CFDictionaryGetTypeID()) return NULL;
    BOOL hasTok = CFDictionaryGetValue(sub, kSecAttrTokenID) != NULL;
    BOOL hasAc = CFDictionaryGetValue(sub, kSecAttrAccessControl) != NULL;
    CFTypeRef acc = CFDictionaryGetValue(sub, kSecAttrAccessible);
    BOOL badAcc = (acc && CFGetTypeID(acc) == CFStringGetTypeID() &&
                   CFEqual(acc, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly));
    if (!hasTok && !hasAc && !badAcc) return NULL;
    CFMutableDictionaryRef copy = CFDictionaryCreateMutableCopy(kCFAllocatorDefault, 0, sub);
    if (!copy) return NULL;
    if (hasTok) CFDictionaryRemoveValue(copy, kSecAttrTokenID);
    if (hasAc) {
        CFDictionaryRemoveValue(copy, kSecAttrAccessControl);
        CFDictionarySetValue(copy, kSecAttrAccessible, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly);
    } else if (badAcc) {
        CFDictionarySetValue(copy, kSecAttrAccessible, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly);
    }
    return copy;
}

static CFDictionaryRef x910_downgrade_keygen_attrs(CFDictionaryRef params) {
    if (!params || CFGetTypeID(params) != CFDictionaryGetTypeID()) return NULL;
    CFDictionaryRef topFixed = x910_downgrade_subdict(params);
    CFTypeRef privObj = CFDictionaryGetValue(params, kSecPrivateKeyAttrs);
    CFDictionaryRef privFixed = (privObj && CFGetTypeID(privObj) == CFDictionaryGetTypeID())
        ? x910_downgrade_subdict((CFDictionaryRef)privObj) : NULL;
    CFTypeRef pubObj = CFDictionaryGetValue(params, kSecPublicKeyAttrs);
    CFDictionaryRef pubFixed = (pubObj && CFGetTypeID(pubObj) == CFDictionaryGetTypeID())
        ? x910_downgrade_subdict((CFDictionaryRef)pubObj) : NULL;
    if (!topFixed && !privFixed && !pubFixed) return NULL;
    CFMutableDictionaryRef out = CFDictionaryCreateMutableCopy(kCFAllocatorDefault, 0, topFixed ?: params);
    if (topFixed) CFRelease(topFixed);
    if (out) {
        if (privFixed) CFDictionarySetValue(out, kSecPrivateKeyAttrs, privFixed);
        if (pubFixed) CFDictionarySetValue(out, kSecPublicKeyAttrs, pubFixed);
    }
    if (privFixed) CFRelease(privFixed);
    if (pubFixed) CFRelease(pubFixed);
    return out;
}

static SecKeyRef x910_sec_key_create_random_key(CFDictionaryRef parameters, CFErrorRef *error) {
    if (gRoles & kRoleKeychain) {
        CFDictionaryRef fixed = x910_downgrade_keygen_attrs(parameters);
        if (fixed) {
            CFErrorRef localErr = NULL;
            SecKeyRef key = SecKeyCreateRandomKey(fixed, &localErr);
            CFRelease(fixed);
            if (__atomic_fetch_add(&gKcKeygenLogCnt, 1, __ATOMIC_RELAXED) < 6) {
                x910_diag("[%s] SecKeyCreateRandomKey downgrade ok=%d err=%ld",
                          gProcName, key != NULL ? 1 : 0, localErr ? (long)CFErrorGetCode(localErr) : 0L);
            }
            if (error) *error = localErr;
            else if (localErr) CFRelease(localErr);
            return key;
        }
    }
    return SecKeyCreateRandomKey(parameters, error);
}

__attribute__((used)) static const struct {
    const void *replacement;
    const void *original;
} gInterpose[] __attribute__((section("__DATA,__interpose"))) = {
    {(const void *)x910_sec_item_add, (const void *)SecItemAdd},
    {(const void *)x910_sec_item_update, (const void *)SecItemUpdate},
    {(const void *)x910_sec_key_create_random_key, (const void *)SecKeyCreateRandomKey},
};

static IMP gOrigAcdAdd, gOrigAcdUpdate, gOrigAcdMgrAdd, gOrigAcdMgrSet;
static BOOL gHookAcdAdd, gHookAcdUpdate, gHookAcdMgrAdd, gHookAcdMgrSet;

static void x910_acd_add(id self, SEL _cmd, id svc, id user, id grp, id pwd, id opts, NSError **err) {
    ((void (*)(id, SEL, id, id, id, id, id, NSError **))gOrigAcdAdd)(self, _cmd, svc, user, grp, pwd, x910_downgrade_dict(opts), err);
}
static void x910_acd_update(id self, SEL _cmd, id svc, id user, id grp, id vals, id opts, NSError **err) {
    ((void (*)(id, SEL, id, id, id, id, id, NSError **))gOrigAcdUpdate)(self, _cmd, svc, user, grp, x910_downgrade_dict(vals), x910_downgrade_dict(opts), err);
}
static void x910_acd_mgr_add(id self, SEL _cmd, id item, id svc, id user, id grp, id acc, BOOL sync, BOOL touchID, NSError **err) {
    (void)touchID;
    ((void (*)(id, SEL, id, id, id, id, id, BOOL, BOOL, NSError **))gOrigAcdMgrAdd)(self, _cmd, item, svc, user, grp, x910_downgrade_acc(acc), sync, NO, err);
}
static void x910_acd_mgr_set(id self, SEL _cmd, id item, id svc, id user, id grp, id acc, BOOL sync, BOOL touchID, id opts, NSError **err) {
    (void)touchID;
    ((void (*)(id, SEL, id, id, id, id, id, BOOL, BOOL, id, NSError **))gOrigAcdMgrSet)(self, _cmd, item, svc, user, grp, x910_downgrade_acc(acc), sync, NO, x910_downgrade_dict(opts), err);
}

// ---- NSBundle lazy-load rehook (catches AMSAccountAuthenticationPlugin in accountsd) ----
static IMP gOrigBundleLoad, gOrigBundleLoadErr, gOrigBundlePrinCls;
static BOOL gHookBundleLoad, gHookBundleLoadErr, gHookBundlePrinCls;

static BOOL x910_bundle_load(id self, SEL _cmd) {
    uint32_t before = __atomic_load_n(&gImageEpoch, __ATOMIC_ACQUIRE);
    BOOL ok = gOrigBundleLoad ? ((BOOL (*)(id, SEL))gOrigBundleLoad)(self, _cmd) : NO;
    uint32_t after = __atomic_load_n(&gImageEpoch, __ATOMIC_ACQUIRE);
    if (ok && before != after && tInBundleRehook == 0) {
        tInBundleRehook++;
        x910_install_all_hooks();
        tInBundleRehook--;
    }
    return ok;
}

static BOOL x910_bundle_load_err(id self, SEL _cmd, NSError **err) {
    uint32_t before = __atomic_load_n(&gImageEpoch, __ATOMIC_ACQUIRE);
    BOOL ok = gOrigBundleLoadErr ? ((BOOL (*)(id, SEL, NSError **))gOrigBundleLoadErr)(self, _cmd, err) : NO;
    uint32_t after = __atomic_load_n(&gImageEpoch, __ATOMIC_ACQUIRE);
    if (ok && before != after && tInBundleRehook == 0) {
        tInBundleRehook++;
        x910_install_all_hooks();
        tInBundleRehook--;
    }
    return ok;
}

static Class x910_bundle_prin_cls(id self, SEL _cmd) {
    uint32_t before = __atomic_load_n(&gImageEpoch, __ATOMIC_ACQUIRE);
    Class cls = gOrigBundlePrinCls ? ((Class (*)(id, SEL))gOrigBundlePrinCls)(self, _cmd) : Nil;
    uint32_t after = __atomic_load_n(&gImageEpoch, __ATOMIC_ACQUIRE);
    if (cls && before != after && tInBundleRehook == 0) {
        tInBundleRehook++;
        x910_install_all_hooks();
        tInBundleRehook--;
    }
    return cls;
}

static void x910_install_all_hooks(void) {
    os_unfair_lock_lock(&gLock);
    if (gRoles & kRoleKeychain) {
        x910_swizzle_name("ACDKeychain", YES, "addItemWithServiceName:username:accessGroup:passwordData:options:error:", (IMP)x910_acd_add, &gOrigAcdAdd, &gHookAcdAdd);
        x910_swizzle_name("ACDKeychain", YES, "updateItemForServiceName:username:accessGroup:newValues:options:error:", (IMP)x910_acd_update, &gOrigAcdUpdate, &gHookAcdUpdate);
        x910_swizzle_name("ACDKeychainManager", YES, "_keychainLock_addItem:forServiceName:username:accessGroup:accessibility:syncable:requiresTouchID:error:", (IMP)x910_acd_mgr_add, &gOrigAcdMgrAdd, &gHookAcdMgrAdd);
        x910_swizzle_name("ACDKeychainManager", YES, "_keychainLock_setItem:forServiceName:username:accessGroup:accessibility:syncable:requiresTouchID:options:error:", (IMP)x910_acd_mgr_set, &gOrigAcdMgrSet, &gHookAcdMgrSet);
    }
    if (gRoles & kRoleMetalVfx) {
        x910_swizzle_name("NBFunction", NO, "functionConstantsDictionary", (IMP)x910_nb_func_consts, &gOrigNbFuncConsts, &gHookNbFuncConsts);
    }
    x910_install_auth_hooks();
    x910_install_store_hooks();
    x910_swizzle_name("NSBundle", NO, "load", (IMP)x910_bundle_load, &gOrigBundleLoad, &gHookBundleLoad);
    x910_swizzle_name("NSBundle", NO, "loadAndReturnError:", (IMP)x910_bundle_load_err, &gOrigBundleLoadErr, &gHookBundleLoadErr);
    x910_swizzle_name("NSBundle", NO, "principalClass", (IMP)x910_bundle_prin_cls, &gOrigBundlePrinCls, &gHookBundlePrinCls);
    os_unfair_lock_unlock(&gLock);
}

static void x910_image_added(const struct mach_header *mh, intptr_t slide) {
    (void)mh; (void)slide;
    if (__atomic_load_n(&gInRegisterAddImage, __ATOMIC_ACQUIRE) != 0) return;
    __atomic_fetch_add(&gImageEpoch, 1u, __ATOMIC_ACQ_REL);
    x910_install_all_hooks();
    if (__atomic_exchange_n(&gLateRetryArmed, 1, __ATOMIC_ACQ_REL) == 0) {
        dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 40LL * NSEC_PER_MSEC), q, ^{ x910_install_all_hooks(); });
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 160LL * NSEC_PER_MSEC), q, ^{
            __atomic_store_n(&gLateRetryArmed, 0, __ATOMIC_RELEASE);
            x910_install_all_hooks();
        });
    }
}

static id x910_find_top_vc(void) {
    Class appCls = NSClassFromString(@"UIApplication");
    if (!appCls) return nil;
    id app = ((id (*)(id, SEL))objc_msgSend)((id)appCls, sel_registerName("sharedApplication"));
    if (!app) return nil;
    id bestWin = nil;
    if ([app respondsToSelector:sel_registerName("connectedScenes")]) {
        id scenes = ((id (*)(id, SEL))objc_msgSend)(app, sel_registerName("connectedScenes"));
        for (id sc in (id<NSFastEnumeration>)scenes) {
            if (![sc respondsToSelector:sel_registerName("windows")]) continue;
            id wins = ((id (*)(id, SEL))objc_msgSend)(sc, sel_registerName("windows"));
            for (id w in (id<NSFastEnumeration>)wins) {
                BOOL hidden = [w respondsToSelector:sel_registerName("isHidden")]
                    ? ((BOOL (*)(id, SEL))objc_msgSend)(w, sel_registerName("isHidden")) : NO;
                if (hidden) continue;
                BOOL isKey = [w respondsToSelector:sel_registerName("isKeyWindow")]
                    ? ((BOOL (*)(id, SEL))objc_msgSend)(w, sel_registerName("isKeyWindow")) : NO;
                id rvc = [w respondsToSelector:sel_registerName("rootViewController")]
                    ? ((id (*)(id, SEL))objc_msgSend)(w, sel_registerName("rootViewController")) : nil;
                if (!rvc) continue;
                if (isKey) { bestWin = w; break; }
                if (!bestWin) bestWin = w;
            }
            if (bestWin) break;
        }
    }
    if (!bestWin && [app respondsToSelector:sel_registerName("keyWindow")]) {
        bestWin = ((id (*)(id, SEL))objc_msgSend)(app, sel_registerName("keyWindow"));
    }
    id vc = (bestWin && [bestWin respondsToSelector:sel_registerName("rootViewController")])
        ? ((id (*)(id, SEL))objc_msgSend)(bestWin, sel_registerName("rootViewController")) : nil;
    int guard = 0;
    while (vc && guard++ < 16 && [vc respondsToSelector:sel_registerName("presentedViewController")]) {
        id next = ((id (*)(id, SEL))objc_msgSend)(vc, sel_registerName("presentedViewController"));
        if (!next || next == vc) break;
        vc = next;
    }
    return vc;
}

typedef struct {
    double x;
    double y;
} X910Pt;

typedef struct {
    double width;
    double height;
} X910Size;

typedef struct {
    X910Pt origin;
    X910Size size;
} X910Rect;

static id x910_find_key_window(void) {
    Class appCls = NSClassFromString(@"UIApplication");
    if (!appCls) return nil;
    id app = ((id (*)(id, SEL))objc_msgSend)((id)appCls, sel_registerName("sharedApplication"));
    if (!app) return nil;
    id bestWin = nil;
    if ([app respondsToSelector:sel_registerName("connectedScenes")]) {
        id scenes = ((id (*)(id, SEL))objc_msgSend)(app, sel_registerName("connectedScenes"));
        for (id sc in (id<NSFastEnumeration>)scenes) {
            if (![sc respondsToSelector:sel_registerName("windows")]) continue;
            id wins = ((id (*)(id, SEL))objc_msgSend)(sc, sel_registerName("windows"));
            for (id w in (id<NSFastEnumeration>)wins) {
                BOOL hidden = [w respondsToSelector:sel_registerName("isHidden")]
                    ? ((BOOL (*)(id, SEL))objc_msgSend)(w, sel_registerName("isHidden")) : NO;
                if (hidden) continue;
                BOOL isKey = [w respondsToSelector:sel_registerName("isKeyWindow")]
                    ? ((BOOL (*)(id, SEL))objc_msgSend)(w, sel_registerName("isKeyWindow")) : NO;
                id rvc = [w respondsToSelector:sel_registerName("rootViewController")]
                    ? ((id (*)(id, SEL))objc_msgSend)(w, sel_registerName("rootViewController")) : nil;
                if (!rvc) continue;
                if (isKey) return w;
                if (!bestWin) bestWin = w;
            }
        }
    }
    if (!bestWin && [app respondsToSelector:sel_registerName("keyWindow")]) {
        bestWin = ((id (*)(id, SEL))objc_msgSend)(app, sel_registerName("keyWindow"));
    }
    return bestWin;
}

static void x910_walk_offer_views(id view, id win, double winW, double winH, int depth,
                                  int *logged, id __strong *bestOut, int *bestScore,
                                  double *bestNx, double *bestNy, double *bestW, double *bestH) {
    if (!view || depth > 28) return;
    BOOL hidden = [view respondsToSelector:sel_registerName("isHidden")]
        ? ((BOOL (*)(id, SEL))objc_msgSend)(view, sel_registerName("isHidden")) : NO;
    if (hidden) return;
    double alpha = [view respondsToSelector:sel_registerName("alpha")]
        ? ((double (*)(id, SEL))objc_msgSend)(view, sel_registerName("alpha")) : 1.0;
    if (alpha <= 0.01) return;

    const char *cname = object_getClassName(view) ?: "";
    if ([view respondsToSelector:sel_registerName("bounds")] &&
        [view respondsToSelector:sel_registerName("convertRect:toView:")]) {
        X910Rect b = ((X910Rect (*)(id, SEL))objc_msgSend)(view, sel_registerName("bounds"));
        if (b.size.width >= 16.0 && b.size.height >= 16.0) {
            X910Rect r = ((X910Rect (*)(id, SEL, X910Rect, id))objc_msgSend)(
                view, sel_registerName("convertRect:toView:"), b, win);
            double cx = r.origin.x + r.size.width * 0.5;
            double cy = r.origin.y + r.size.height * 0.5;
            double nx = (winW > 1.0) ? (cx / winW) : 0.0;
            double ny = (winH > 1.0) ? (cy / winH) : 0.0;
            bool isOffer = (strstr(cname, "OfferButton") != NULL || strstr(cname, "Offer") != NULL);
            bool isBtn = isOffer || (strstr(cname, "DynamicTypeButton") != NULL) ||
                         (strstr(cname, "UIButton") != NULL) ||
                         (NSClassFromString(@"UIControl") && [view isKindOfClass:NSClassFromString(@"UIControl")]);
            if (isBtn && ny > 0.12 && ny < 0.78 && nx > 0.0 && nx < 1.0) {
                if (*logged < 12) {
                    (*logged)++;
                    x910_diag("[%s] btn cls=%s nx=%.4f ny=%.4f w=%.0f h=%.0f",
                              gProcName, cname, nx, ny, r.size.width, r.size.height);
                }
                int score = 0;
                if (strstr(cname, "OfferButton") != NULL) score += 100;
                else if (strstr(cname, "Offer") != NULL) score += 50;
                else if (NSClassFromString(@"UIControl") && [view isKindOfClass:NSClassFromString(@"UIControl")]) score += 10;
                if (nx < 0.35 && ny > 0.25 && ny < 0.68) score += 30;
                if (score > *bestScore) {
                    *bestScore = score;
                    *bestOut = view;
                    *bestNx = nx;
                    *bestNy = ny;
                    *bestW = r.size.width;
                    *bestH = r.size.height;
                }
            }
        }
    }
    if ([view respondsToSelector:sel_registerName("subviews")]) {
        id subs = ((id (*)(id, SEL))objc_msgSend)(view, sel_registerName("subviews"));
        for (id sub in (id<NSFastEnumeration>)subs) {
            x910_walk_offer_views(sub, win, winW, winH, depth + 1, logged, bestOut, bestScore, bestNx, bestNy, bestW, bestH);
        }
    }
}

static void x910_fire_controls_in_subtree(id view, int depth, int *fired) {
    if (!view || depth > 8) return;
    Class ctrlCls = NSClassFromString(@"UIControl");
    if (ctrlCls && [view isKindOfClass:ctrlCls] && [view respondsToSelector:sel_registerName("sendActionsForControlEvents:")]) {
        ((void (*)(id, SEL, NSUInteger))objc_msgSend)(view, sel_registerName("sendActionsForControlEvents:"), (1UL << 6));
        ((void (*)(id, SEL, NSUInteger))objc_msgSend)(view, sel_registerName("sendActionsForControlEvents:"), (1UL << 13));
        (*fired)++;
    }
    if ([view respondsToSelector:sel_registerName("subviews")]) {
        id subs = ((id (*)(id, SEL))objc_msgSend)(view, sel_registerName("subviews"));
        for (id sub in (id<NSFastEnumeration>)subs) {
            x910_fire_controls_in_subtree(sub, depth + 1, fired);
        }
    }
}

static void x910_run_offer_tap_action(BOOL fireControls) {
    dispatch_async(dispatch_get_main_queue(), ^{
        @autoreleasepool {
            dlopen("/System/Library/Frameworks/UIKit.framework/UIKit", RTLD_NOW);
            id win = x910_find_key_window();
            if (!win || ![win respondsToSelector:sel_registerName("bounds")]) {
                x910_diag("[%s] offer-tap no_key_window fire=%d", gProcName, fireControls ? 1 : 0);
                return;
            }
            X910Rect wb = ((X910Rect (*)(id, SEL))objc_msgSend)(win, sel_registerName("bounds"));
            x910_diag("[%s] offer-tap win=%.0fx%.0f fire=%d", gProcName, wb.size.width, wb.size.height, fireControls ? 1 : 0);
            int logged = 0, bestScore = 0;
            double bestNx = 0.0, bestNy = 0.0, bestW = 0.0, bestH = 0.0;
            id bestView = nil;
            x910_walk_offer_views(win, win, wb.size.width, wb.size.height, 0, &logged, &bestView, &bestScore, &bestNx, &bestNy, &bestW, &bestH);
            if (bestView) {
                const char *cname = object_getClassName(bestView) ?: "nil";
                x910_diag("[%s] OFFER_TARGET cls=%s score=%d nx=%.4f ny=%.4f w=%.0f h=%.0f fire=%d",
                          gProcName, cname, bestScore, bestNx, bestNy, bestW, bestH, fireControls ? 1 : 0);
                if (fireControls) {
                    int fired = 0;
                    x910_fire_controls_in_subtree(bestView, 0, &fired);
                    id cur = bestView;
                    Class ctrlCls = NSClassFromString(@"UIControl");
                    for (int up = 0; up < 3 && cur; ++up) {
                        if ([cur respondsToSelector:sel_registerName("superview")]) {
                            cur = ((id (*)(id, SEL))objc_msgSend)(cur, sel_registerName("superview"));
                        } else {
                            break;
                        }
                        if (cur && ctrlCls && [cur isKindOfClass:ctrlCls] &&
                            [cur respondsToSelector:sel_registerName("sendActionsForControlEvents:")]) {
                            ((void (*)(id, SEL, NSUInteger))objc_msgSend)(cur, sel_registerName("sendActionsForControlEvents:"), (1UL << 6));
                            fired++;
                        }
                    }
                    x910_diag("[%s] offer-tap fired_controls=%d", gProcName, fired);
                }
            } else {
                x910_diag("[%s] offer-tap no_target logged=%d fire=%d", gProcName, logged, fireControls ? 1 : 0);
            }
        }
    });
}

static void x910_run_asd_redownload_action(uint64_t itemID) {
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        @autoreleasepool {
            @try {
                dlopen("/System/Library/PrivateFrameworks/AppStoreDaemon.framework/AppStoreDaemon", RTLD_NOW);
                x910_install_all_hooks();
                Class histCls = NSClassFromString(@"ASDPurchaseHistory");
                Class qCls = NSClassFromString(@"ASDPurchaseHistoryQuery");
                Class pCls = NSClassFromString(@"ASDPurchase");
                Class mgrCls = NSClassFromString(@"ASDPurchaseManager");
                x910_diag("[%s] ASDRedl enter item=%llu hist=%d q=%d p=%d mgr=%d",
                          gProcName, (unsigned long long)itemID, histCls != Nil, qCls != Nil, pCls != Nil, mgrCls != Nil);
                if (!pCls || !mgrCls) {
                    x910_diag("[%s] ASDRedl missing_cls p=%d mgr=%d", gProcName, pCls != Nil, mgrCls != Nil);
                    return;
                }
                __block int started = 0;
                void (^runPurchase)(id) = ^(id appObj) {
                    if (!__sync_bool_compare_and_swap(&started, 0, 1)) return;
                    @autoreleasepool {
                        id p = [[pCls alloc] init];
                        BOOL usedHist = NO;
                        if (appObj) {
                            id sid = [appObj respondsToSelector:sel_registerName("storeItemID")]
                                ? ((id (*)(id, SEL))objc_msgSend)(appObj, sel_registerName("storeItemID")) : nil;
                            id bid = [appObj respondsToSelector:sel_registerName("bundleID")]
                                ? ((id (*)(id, SEL))objc_msgSend)(appObj, sel_registerName("bundleID")) : nil;
                            id rp = [appObj respondsToSelector:sel_registerName("redownloadParams")]
                                ? ((id (*)(id, SEL))objc_msgSend)(appObj, sel_registerName("redownloadParams")) : nil;
                            id dsid = [appObj respondsToSelector:sel_registerName("purchaserDSID")]
                                ? ((id (*)(id, SEL))objc_msgSend)(appObj, sel_registerName("purchaserDSID")) : nil;
                            if (sid && [p respondsToSelector:sel_registerName("setItemID:")])
                                ((void (*)(id, SEL, id))objc_msgSend)(p, sel_registerName("setItemID:"), sid);
                            if (bid && [p respondsToSelector:sel_registerName("setBundleID:")])
                                ((void (*)(id, SEL, id))objc_msgSend)(p, sel_registerName("setBundleID:"), bid);
                            if ([rp isKindOfClass:NSString.class] && [(NSString *)rp length] > 0 &&
                                [p respondsToSelector:sel_registerName("setBuyParameters:")]) {
                                ((void (*)(id, SEL, id))objc_msgSend)(p, sel_registerName("setBuyParameters:"), rp);
                                usedHist = YES;
                            }
                            if (dsid && [p respondsToSelector:sel_registerName("setAccountIdentifier:")])
                                ((void (*)(id, SEL, id))objc_msgSend)(p, sel_registerName("setAccountIdentifier:"), dsid);
                        }
                        if (!usedHist) {
                            if ([p respondsToSelector:sel_registerName("setItemID:")])
                                ((void (*)(id, SEL, id))objc_msgSend)(p, sel_registerName("setItemID:"), @(itemID));
                            NSString *bp = [NSString stringWithFormat:@"productType=C&price=0&salableAdamId=%llu&pg=default&appExtVrsId=0", (unsigned long long)itemID];
                            if ([p respondsToSelector:sel_registerName("setBuyParameters:")])
                                ((void (*)(id, SEL, id))objc_msgSend)(p, sel_registerName("setBuyParameters:"), bp);
                        }
                        if ([p respondsToSelector:sel_registerName("setIsRedownload:")])
                            ((void (*)(id, SEL, BOOL))objc_msgSend)(p, sel_registerName("setIsRedownload:"), YES);
                        if ([p respondsToSelector:sel_registerName("setCreatesJobs:")])
                            ((void (*)(id, SEL, BOOL))objc_msgSend)(p, sel_registerName("setCreatesJobs:"), YES);
                        x910_diag("[%s] ASDRedl start item=%llu usedHist=%d", gProcName, (unsigned long long)itemID, usedHist ? 1 : 0);
                        id mgr = ((id (*)(id, SEL))objc_msgSend)((id)mgrCls, sel_registerName("sharedManager"));
                        void (^done)(id, NSError *) = ^(id resp, NSError *err) {
                            NSUInteger icnt = 0;
                            int itemOk = -1;
                            NSError *itemErr = nil;
                            if (resp && [resp respondsToSelector:sel_registerName("items")]) {
                                id items = ((id (*)(id, SEL))objc_msgSend)(resp, sel_registerName("items"));
                                if ([items isKindOfClass:NSArray.class]) {
                                    NSArray *arr = (NSArray *)items;
                                    icnt = arr.count;
                                    id first = arr.firstObject;
                                    if (first) {
                                        if ([first respondsToSelector:sel_registerName("success")])
                                            itemOk = ((BOOL (*)(id, SEL))objc_msgSend)(first, sel_registerName("success")) ? 1 : 0;
                                        if ([first respondsToSelector:sel_registerName("error")])
                                            itemErr = ((id (*)(id, SEL))objc_msgSend)(first, sel_registerName("error"));
                                    }
                                }
                            }
                            NSError *under = [itemErr.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class]
                                ? itemErr.userInfo[NSUnderlyingErrorKey]
                                : ([err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class] ? err.userInfo[NSUnderlyingErrorKey] : nil);
                            x910_diag("[%s] ASDRedl done items=%lu itemOk=%d err=%s:%ld iErr=%s:%ld under=%s:%ld",
                                      gProcName, (unsigned long)icnt, itemOk,
                                      err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L,
                                      itemErr ? (itemErr.domain.UTF8String ?: "nil") : "none", itemErr ? (long)itemErr.code : 0L,
                                      under ? (under.domain.UTF8String ?: "nil") : "none", under ? (long)under.code : 0L);
                        };
                        ((void (*)(id, SEL, id, id))objc_msgSend)(mgr, sel_registerName("startPurchase:withResultHandler:"), p, done);
                    }
                };
                if (!histCls || !qCls || itemID == 0ULL) {
                    runPurchase(nil);
                    return;
                }
                id hist = ((id (*)(id, SEL))objc_msgSend)((id)histCls, sel_registerName("sharedInstance"));
                id q = [[qCls alloc] init];
                if ([q respondsToSelector:sel_registerName("setStoreIDs:")])
                    ((void (*)(id, SEL, id))objc_msgSend)(q, sel_registerName("setStoreIDs:"), @[@(itemID)]);
                void (^qDone2)(NSArray *, NSError *) = ^(NSArray *apps2, NSError *qe2) {
                    x910_diag("[%s] ASDHistory2 item=%llu found=%lu err=%s:%ld",
                              gProcName, (unsigned long long)itemID, (unsigned long)apps2.count,
                              qe2 ? (qe2.domain.UTF8String ?: "nil") : "none", qe2 ? (long)qe2.code : 0L);
                    runPurchase(apps2.firstObject);
                };
                void (^qDone1)(NSArray *, NSError *) = ^(NSArray *apps, NSError *qe) {
                    x910_diag("[%s] ASDHistory1 item=%llu found=%lu err=%s:%ld",
                              gProcName, (unsigned long long)itemID, (unsigned long)apps.count,
                              qe ? (qe.domain.UTF8String ?: "nil") : "none", qe ? (long)qe.code : 0L);
                    if (apps.count > 0) {
                        runPurchase(apps.firstObject);
                        return;
                    }
                    if ([hist respondsToSelector:sel_registerName("updateWithCompletionHandler:")]) {
                        void (^updDone)(NSError *) = ^(NSError *ue) {
                            x910_diag("[%s] ASDHistory update err=%s:%ld",
                                      gProcName, ue ? (ue.domain.UTF8String ?: "nil") : "none", ue ? (long)ue.code : 0L);
                            ((void (*)(id, SEL, id, id))objc_msgSend)(hist, sel_registerName("executeQuery:withResultHandler:"), q, qDone2);
                        };
                        ((void (*)(id, SEL, id))objc_msgSend)(hist, sel_registerName("updateWithCompletionHandler:"), updDone);
                    } else {
                        runPurchase(nil);
                    }
                };
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 4LL * NSEC_PER_SEC),
                               dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
                    if (__atomic_load_n(&started, __ATOMIC_ACQUIRE) == 0) {
                        x910_diag("[%s] ASDRedl timeout_fallback item=%llu", gProcName, (unsigned long long)itemID);
                        runPurchase(nil);
                    }
                });
                ((void (*)(id, SEL, id, id))objc_msgSend)(hist, sel_registerName("executeQuery:withResultHandler:"), q, qDone1);
            } @catch (NSException *ex) {
                x910_diag("[%s] ASDRedl exc=%s", gProcName, ex.name.UTF8String ?: "exc");
            }
        }
    });
}

static void x910_run_dismiss_alert_action(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        @autoreleasepool {
            dlopen("/System/Library/Frameworks/UIKit.framework/UIKit", RTLD_NOW);
            Class alertCls = NSClassFromString(@"UIAlertController");
            id topVC = x910_find_top_vc();
            id target = nil;
            if (alertCls && topVC && [topVC isKindOfClass:alertCls]) {
                target = topVC;
            } else if (topVC && [topVC respondsToSelector:sel_registerName("presentedViewController")]) {
                id pres = ((id (*)(id, SEL))objc_msgSend)(topVC, sel_registerName("presentedViewController"));
                if (alertCls && pres && [pres isKindOfClass:alertCls]) {
                    target = pres;
                }
            }
            if (target && [target respondsToSelector:sel_registerName("dismissViewControllerAnimated:completion:")]) {
                ((void (*)(id, SEL, BOOL, id))objc_msgSend)(
                    target, sel_registerName("dismissViewControllerAnimated:completion:"), NO, nil);
                x910_diag("[%s] dismiss-alert topVC=%s dismissed=1",
                          gProcName, object_getClassName(target) ?: "alert");
            } else {
                x910_diag("[%s] dismiss-alert topVC=%s dismissed=0",
                          gProcName, topVC ? (object_getClassName(topVC) ?: "vc") : "nil");
            }
        }
    });
}

static void x910_start_test_inapp_poller(void) {
    if (strcmp(gProcName, "AppStore") != 0 && strcmp(gProcName, "Preferences") != 0 && strcmp(gProcName, "Music") != 0) {
        return;
    }
    dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_UTILITY, 0);
    gTestPollTimer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, q);
    if (!gTestPollTimer) return;
    dispatch_source_set_timer(gTestPollTimer, dispatch_time(DISPATCH_TIME_NOW, 3LL * NSEC_PER_SEC), 2LL * NSEC_PER_SEC, 500LL * NSEC_PER_MSEC);
    dispatch_source_set_event_handler(gTestPollTimer, ^{
        @autoreleasepool {
            if (!x910_is_test_boot()) {
                if (__atomic_load_n(&gTestBootState, __ATOMIC_ACQUIRE) == -1 && gTestPollTimer) {
                    dispatch_source_cancel(gTestPollTimer);
                    gTestPollTimer = nil;
                }
                return;
            }
            char path[96];
            snprintf(path, sizeof(path), "/inapp-poll?proc=%s", gProcName);
            int st = 0;
            NSData *resp = x910_loopback_http(7912, "GET", path, NULL, nil, 1, &st);
            if (st != 200 || !resp.length) return;
            id parsed = [NSJSONSerialization JSONObjectWithData:resp options:0 error:nil];
            if (![parsed isKindOfClass:NSDictionary.class] || ![parsed[@"pending"] boolValue]) return;
            NSString *action = [parsed[@"action"] isKindOfClass:NSString.class] ? parsed[@"action"] : nil;
            uint64_t itemID = [parsed[@"item_id"] isKindOfClass:NSNumber.class] ? [parsed[@"item_id"] unsignedLongLongValue] : 0ULL;
            if (action.length > 0) {
                if ([action isEqualToString:@"offer-probe"]) {
                    x910_run_offer_tap_action(NO);
                } else if ([action isEqualToString:@"offer-tap"]) {
                    x910_run_offer_tap_action(YES);
                } else if ([action isEqualToString:@"asd-redownload"]) {
                    x910_run_asd_redownload_action(itemID);
                } else if ([action isEqualToString:@"dismiss-alert"]) {
                    x910_run_dismiss_alert_action();
                }
                return;
            }
            NSString *u = [parsed[@"u"] isKindOfClass:NSString.class] ? parsed[@"u"] : nil;
            NSString *p = [parsed[@"p"] isKindOfClass:NSString.class] ? parsed[@"p"] : nil;
            NSInteger svc = [parsed[@"service_type"] isKindOfClass:NSNumber.class] ? [parsed[@"service_type"] integerValue] : 2;
            if (!u.length || !p.length) return;
            dispatch_async(dispatch_get_main_queue(), ^{
                @autoreleasepool {
                    dlopen("/System/Library/Frameworks/UIKit.framework/UIKit", RTLD_NOW);
                    dlopen("/System/Library/PrivateFrameworks/AuthKit.framework/AuthKit", RTLD_NOW);
                    dlopen("/System/Library/PrivateFrameworks/AuthKitUI.framework/AuthKitUI", RTLD_NOW);
                    x910_install_all_hooks();
                    id topVC = x910_find_top_vc();
                    x910_diag("[%s] inapp-runner start svc=%ld topVC=%s",
                              gProcName, (long)svc, topVC ? object_getClassName(topVC) : "nil");
                    Class ctxCls = NSClassFromString(@"AKAppleIDAuthenticationInAppContext");
                    Class ctrlCls = NSClassFromString(@"AKAppleIDAuthenticationController");
                    if (!ctxCls || !ctrlCls) {
                        x910_diag("[%s] inapp-runner class_missing ctx=%d ctrl=%d", gProcName, ctxCls != Nil, ctrlCls != Nil);
                        return;
                    }
                    id ctx = [[ctxCls alloc] init];
                    id ctrl = [[ctrlCls alloc] init];
                    gTestInAppCtx = ctx;
                    gTestInAppCtrl = ctrl;
                    if (topVC && [ctx respondsToSelector:sel_registerName("setPresentingViewController:")]) {
                        ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("setPresentingViewController:"), topVC);
                    }
                    if ([ctx respondsToSelector:sel_registerName("setUsername:")]) {
                        ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("setUsername:"), u);
                    }
                    if ([ctx respondsToSelector:sel_registerName("_setPassword:")]) {
                        ((void (*)(id, SEL, id))objc_msgSend)(ctx, sel_registerName("_setPassword:"), p);
                    }
                    if ([ctx respondsToSelector:sel_registerName("setIsUsernameEditable:")]) {
                        ((void (*)(id, SEL, BOOL))objc_msgSend)(ctx, sel_registerName("setIsUsernameEditable:"), NO);
                    }
                    if ([ctx respondsToSelector:sel_registerName("setDisableProximityAuth:")]) {
                        ((void (*)(id, SEL, BOOL))objc_msgSend)(ctx, sel_registerName("setDisableProximityAuth:"), YES);
                    }
                    if (svc > 0 && [ctx respondsToSelector:sel_registerName("setServiceType:")]) {
                        ((void (*)(id, SEL, NSInteger))objc_msgSend)(ctx, sel_registerName("setServiceType:"), svc);
                    }
                    void (^done)(NSDictionary *, NSError *) = ^(NSDictionary *res, NSError *err) {
                        NSError *under = [err.userInfo[NSUnderlyingErrorKey] isKindOfClass:NSError.class] ? err.userInfo[NSUnderlyingErrorKey] : nil;
                        x910_diag("[%s] inapp-runner completion ok=%d err=%s:%ld under=%s:%ld",
                                  gProcName, res != nil ? 1 : 0,
                                  err ? (err.domain.UTF8String ?: "nil") : "none", err ? (long)err.code : 0L,
                                  under ? (under.domain.UTF8String ?: "nil") : "none", under ? (long)under.code : 0L);
                    };
                    ((void (*)(id, SEL, id, id))objc_msgSend)(ctrl, sel_registerName("authenticateWithContext:completion:"), ctx, done);
                }
            });
        }
    });
    dispatch_resume(gTestPollTimer);
}

__attribute__((constructor)) static void x910_apple_compat_init(void) {
    const char *prog = getprogname();
    gLog = os_log_create("org.unixnu.x910.applecompat", "compat");
    if (!prog || !prog[0]) return;
    strlcpy(gProcName, prog, sizeof(gProcName));

    if (!strcmp(prog, "mobileactivationd")) {
        gRoles = kRoleActivation;
    } else if (!strcmp(prog, "cdpd")) {
        gRoles = kRoleCdpGuard | kRoleKeychain;
    } else if (!strcmp(prog, "akd")) {
        gRoles = kRoleKeychain | kRoleAnisette | kRoleAkdGsa;
    } else if (!strcmp(prog, "appleaccountd") || !strcmp(prog, "ind") || !strcmp(prog, "familycircled")) {
        gRoles = kRoleKeychain | kRoleAnisette | kRoleAaAlign;
    } else if (!strcmp(prog, "accountsd")) {
        gRoles = kRoleMescal | kRoleKeychain | kRoleAnisette | kRoleAaAlign | kRoleStoreAuth;
    } else if (!strcmp(prog, "Preferences")) {
        gRoles = kRoleMescal | kRoleKeychain | kRoleAnisette | kRoleAaAlign | kRoleStoreAuth | kRoleMetalVfx;
    } else if (!strcmp(prog, "AppStore") || !strcmp(prog, "Music") || !strcmp(prog, "MusicKitUI") ||
               !strcmp(prog, "StoreKitUISceneService")) {
        gRoles = kRoleMescal | kRoleKeychain | kRoleAnisette | kRoleStoreAuth | kRoleMetalVfx;
    } else if (!strcmp(prog, "musicd") || !strcmp(prog, "mediaplaybackd") ||
               !strcmp(prog, "itunescloudd") || !strcmp(prog, "appstored") || !strcmp(prog, "itunesstored") ||
               !strcmp(prog, "amsaccountsd") || !strcmp(prog, "amsengagementd") || !strcmp(prog, "storekitd") ||
               !strcmp(prog, "jetpackassetd") || !strcmp(prog, "AKAppSSOExtension") ||
               !strcmp(prog, "AKSecondFactorEntryAlert") || !strcmp(prog, "AKSecondFactorAlert") ||
               !strcmp(prog, "AMSEngagementViewExtension") || !strcmp(prog, "AMSProductPageExtension")) {
        gRoles = kRoleMescal | kRoleKeychain | kRoleAnisette | kRoleStoreAuth;
    }

    if (gRoles != kRoleNone) {
        x910_setup_mesa_shader_cache();
        x910_install_all_hooks();
        __atomic_store_n(&gInRegisterAddImage, 1, __ATOMIC_RELEASE);
        _dyld_register_func_for_add_image(x910_image_added);
        __atomic_store_n(&gInRegisterAddImage, 0, __ATOMIC_RELEASE);
        x910_install_all_hooks();
        x910_diag("[%s] compat active roles=0x%x", gProcName, gRoles);
        x910_start_test_inapp_poller();
    }
}
