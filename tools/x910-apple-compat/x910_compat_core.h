// SPDX-License-Identifier: MIT
// Shared loopback HTTP, diagnostic logging, and Objective-C runtime helpers for libx910-apple-compat.

#pragma once

#import <Foundation/Foundation.h>
#import <Security/Security.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <os/lock.h>
#include <os/log.h>
#include <stdbool.h>
#include <stdint.h>

enum : unsigned {
    kRoleNone       = 0,
    kRoleMescal     = 1u << 0,
    kRoleKeychain   = 1u << 1,
    kRoleAnisette   = 1u << 2,
    kRoleStoreAuth  = 1u << 3,
    kRoleAkdGsa     = 1u << 4,
    kRoleAaAlign    = 1u << 5,
    kRoleActivation = 1u << 6,
    kRoleCdpGuard   = 1u << 7,
    kRoleMetalVfx   = 1u << 8,
};

extern unsigned gRoles;
extern char gProcName[64];
extern os_unfair_lock gLock;
extern os_log_t gLog;

#ifdef __cplusplus
extern "C" {
#endif

void x910_diag(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
BOOL x910_is_test_boot(void);
NSData *x910_loopback_http(uint16_t port, const char *method, const char *path,
                           const char *contentType, NSData *body, int timeoutSec, int *statusOut);
NSDictionary *x910_ani_get(const char *path, int *statusOut);
NSData *x910_sapd_sign(NSData *payload);
BOOL x910_swizzle_cls(Class cls, BOOL isClassMethod, const char *selName,
                      IMP replacement, IMP *origOut, BOOL *flag);
BOOL x910_swizzle_name(const char *className, BOOL isClassMethod, const char *selName,
                       IMP replacement, IMP *origOut, BOOL *flag);
BOOL x910_url_is_gsa(NSString *urlStr);
BOOL x910_url_is_icloud(NSString *urlStr);
BOOL x910_url_is_aa_token_exchange(NSString *urlStr);
void x910_dict_set_ci(NSMutableDictionary *dict, NSString *key, id val);
id x910_dict_get_ci(NSDictionary *dict, NSString *key);
void x910_install_auth_hooks(void);
void x910_install_store_hooks(void);

#ifdef __cplusplus
}
#endif
