// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <CFNetwork/CFProxySupport.h>
#import <Network/Network.h>
#import <SystemConfiguration/SCDynamicStore.h>
#import <SystemConfiguration/SCNetworkConfiguration.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>

static NSString *publicProxyKind(NSURL *url, NSDictionary *settings) {
    NSArray *routes = CFBridgingRelease(CFNetworkCopyProxiesForURL(
        (__bridge CFURLRef)url, (__bridge CFDictionaryRef)settings));
    NSDictionary *route = routes.firstObject;
    if (![route isKindOfClass:NSDictionary.class]) return @"unavailable";
    NSString *type = route[(__bridge NSString *)kCFProxyTypeKey];
    if ([type isEqualToString:(__bridge NSString *)kCFProxyTypeNone]) return @"direct";
    if ([type isEqualToString:(__bridge NSString *)kCFProxyTypeAutoConfigurationURL] ||
        [type isEqualToString:(__bridge NSString *)kCFProxyTypeAutoConfigurationJavaScript]) return @"automatic";
    return type.length ? @"proxy" : @"unavailable";
}

// Inspect the primary system route for fixed public URLs without executing
// a PAC script, opening a connection, or returning proxy addresses.
static void publicProxyProbe(void) {
    NSDictionary *settings = CFBridgingRelease(CFNetworkCopySystemProxySettings());
    if (![settings isKindOfClass:NSDictionary.class]) {
        report(@"public-proxy settings unavailable");
        return;
    }
    report(@"public-proxy bag=%@ appstore=%@ music=%@",
        publicProxyKind([NSURL URLWithString:@"https://bag.itunes.apple.com/bag.xml"], settings),
        publicProxyKind([NSURL URLWithString:@"https://apps.apple.com/es/app/apple-books/id364709193"], settings),
        publicProxyKind([NSURL URLWithString:@"https://music.apple.com/es/artist/johann-sebastian-bach/11862"], settings));
}

static int publicTCPConnect(const struct addrinfo *address) {
    int fd = socket(address->ai_family, address->ai_socktype, address->ai_protocol);
    if (fd < 0) return errno;
    int error = 0;
    if (fcntl(fd, F_SETFL, O_NONBLOCK) < 0) {
        error = errno;
    } else if (connect(fd, address->ai_addr, address->ai_addrlen) < 0) {
        error = errno;
        if (error == EINPROGRESS) {
            struct pollfd wait = { .fd = fd, .events = POLLOUT };
            int result = poll(&wait, 1, 1500);
            if (result < 0) error = errno;
            else if (result == 0) error = ETIMEDOUT;
            else {
                socklen_t length = sizeof(error);
                if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &length) < 0) error = errno;
            }
        }
    }
    close(fd);
    return error;
}

static NSDictionary *publicStoreDictionary(SCDynamicStoreRef store, CFStringRef key,
                                            CFPropertyListRef (*copy)(SCDynamicStoreRef, CFStringRef)) {
    id value = CFBridgingRelease(copy(store, key));
    return [value isKindOfClass:NSDictionary.class] ? value : nil;
}

static NSString *publicNetworkConfig(void) {
    void *lib = dlopen("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration", RTLD_LAZY);
    if (!lib) return @"unavailable";
    // The running iPadOS exports these store readers even though its SDK marks
    // them unavailable. Discover them at runtime and handle missing symbols.
    SCDynamicStoreRef (*create)(CFAllocatorRef, CFStringRef, SCDynamicStoreCallBack, SCDynamicStoreContext *) =
        dlsym(lib, "SCDynamicStoreCreate");
    CFPropertyListRef (*copy)(SCDynamicStoreRef, CFStringRef) = dlsym(lib, "SCDynamicStoreCopyValue");
    SCDynamicStoreRef store = create && copy ? create(NULL, CFSTR("X910 public path diagnosis"), NULL, NULL) : NULL;
    if (!store) {
        dlclose(lib);
        return @"no store session";
    }

    NSDictionary *global4 = publicStoreDictionary(store, CFSTR("State:/Network/Global/IPv4"), copy);
    NSDictionary *globalDNS = publicStoreDictionary(store, CFSTR("State:/Network/Global/DNS"), copy);
    NSDictionary *link = publicStoreDictionary(store, CFSTR("State:/Network/Interface/en0/Link"), copy);
    NSDictionary *local4 = publicStoreDictionary(store, CFSTR("State:/Network/Interface/en0/IPv4"), copy);
    NSNumber *active = [link[@"Active"] isKindOfClass:NSNumber.class] ? link[@"Active"] : nil;
    CFArrayRef (*copyKeys)(SCDynamicStoreRef, CFStringRef) = dlsym(lib, "SCDynamicStoreCopyKeyList");
    NSArray<NSString *> *keys = copyKeys ? CFBridgingRelease(copyKeys(store, CFSTR("^State:/Network/Service/[^/]+/IPv4$"))) : nil;
    NSUInteger en0Services = 0, en0WithRouter = 0, en0WithDNS = 0, en0Scoped = 0;
    for (NSString *key in keys) {
        NSDictionary *ipv4 = publicStoreDictionary(store, (__bridge CFStringRef)key, copy);
        if (![@"en0" isEqual:ipv4[@"InterfaceName"]]) continue;
        ++en0Services;
        en0WithRouter += ipv4[@"Router"] != nil;
        NSString *service = [key stringByDeletingLastPathComponent];
        NSString *dnsKey = [service stringByAppendingString:@"/DNS"];
        NSDictionary *dns = publicStoreDictionary(store, (__bridge CFStringRef)dnsKey, copy);
        en0WithDNS += dns[@"ServerAddresses"] != nil;
        NSDictionary *rank = publicStoreDictionary(store, (__bridge CFStringRef)service, copy);
        en0Scoped += [@[@"Never", @"Scoped"] containsObject:rank[@"PrimaryRank"] ?: NSNull.null];
    }
    CFRelease(store);
    dlclose(lib);
    return [NSString stringWithFormat:@"global4=%d primary=%d router=%d global_dns=%d servers=%d en0_link=%d active=%d en0_ipv4=%d service_scan=%d en0_services=%lu service_router=%lu service_dns=%lu service_scoped=%lu",
            global4 != nil, global4[@"PrimaryInterface"] != nil, global4[@"Router"] != nil,
            globalDNS != nil, globalDNS[@"ServerAddresses"] != nil,
            link != nil, active.boolValue, local4 != nil, keys != nil,
            (unsigned long)en0Services, (unsigned long)en0WithRouter,
            (unsigned long)en0WithDNS, (unsigned long)en0Scoped];
}

// Ask IPConfiguration to re-evaluate the existing en0 lease. Do not edit
// preferences, route tables, DNS settings or the interface's rank.
static void publicNetworkRenew(void) {
    void *lib = dlopen("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration", RTLD_LAZY);
    if (!lib) { report(@"public-net renew unavailable"); return; }
    CFArrayRef (*copyAll)(void) = dlsym(lib, "SCNetworkInterfaceCopyAll");
    CFStringRef (*getName)(SCNetworkInterfaceRef) = dlsym(lib, "SCNetworkInterfaceGetBSDName");
    Boolean (*refresh)(SCNetworkInterfaceRef) = dlsym(lib, "SCNetworkInterfaceForceConfigurationRefresh");
    int (*lastError)(void) = dlsym(lib, "SCError");
    CFArrayRef interfaces = copyAll && getName && refresh ? copyAll() : NULL;
    BOOL found = NO, accepted = NO;
    int error = 0;
    if (interfaces) {
        for (CFIndex i = 0, n = CFArrayGetCount(interfaces); i < n; ++i) {
            SCNetworkInterfaceRef interface = CFArrayGetValueAtIndex(interfaces, i);
            CFStringRef name = getName(interface);
            if (!name || !CFEqual(name, CFSTR("en0"))) continue;
            found = YES;
            accepted = refresh(interface);
            error = !accepted && lastError ? lastError() : 0;
            break;
        }
        CFRelease(interfaces);
    }
    dlclose(lib);
    report(@"public-net renew en0=%d accepted=%d error=%d", found, accepted, error);
}

// Signed-out control for the public bag host. Never report addresses or network names.
static void publicNetworkProbe(void) {
    dispatch_queue_t pathQueue = dispatch_queue_create("x910.public-network.path", DISPATCH_QUEUE_SERIAL);
    dispatch_semaphore_t pathReady = dispatch_semaphore_create(0);
    nw_path_monitor_t monitor = nw_path_monitor_create();
    __block int status = 0, reason = 0, ipv4 = 0, ipv6 = 0, dns = 0, wifi = 0;
    __block BOOL sampled = NO;
    nw_path_monitor_set_queue(monitor, pathQueue);
    nw_path_monitor_set_update_handler(monitor, ^(nw_path_t path) {
        if (sampled) return;
        sampled = YES;
        status = nw_path_get_status(path);
        if (status == nw_path_status_unsatisfied) reason = nw_path_get_unsatisfied_reason(path);
        ipv4 = nw_path_has_ipv4(path);
        ipv6 = nw_path_has_ipv6(path);
        dns = nw_path_has_dns(path);
        wifi = nw_path_uses_interface_type(path, nw_interface_type_wifi);
        dispatch_semaphore_signal(pathReady);
    });
    nw_path_monitor_start(monitor);

    dispatch_semaphore_t socketReady = dispatch_semaphore_create(0);
    __block int resolver = 0, tcp4 = -1, tcp6 = -1;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        const struct addrinfo hints = { .ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM };
        struct addrinfo *addresses = NULL;
        resolver = getaddrinfo("bag.itunes.apple.com", "443", &hints, &addresses);
        if (resolver == 0) {
            for (const struct addrinfo *a = addresses; a; a = a->ai_next) {
                if (a->ai_family == AF_INET && tcp4 == -1) tcp4 = publicTCPConnect(a);
                if (a->ai_family == AF_INET6 && tcp6 == -1) tcp6 = publicTCPConnect(a);
                if (tcp4 != -1 && tcp6 != -1) break;
            }
            freeaddrinfo(addresses);
        }
        dispatch_semaphore_signal(socketReady);
    });

    dispatch_semaphore_t configReady = dispatch_semaphore_create(0);
    __block NSString *configuration;
    __block int directTCP = -1;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        // The TCP-only public control avoids the local resolver. It sends no
        // payload or credentials and installs no routes or resolver settings.
        struct sockaddr_in address = { .sin_len = sizeof(address), .sin_family = AF_INET,
                                       .sin_addr.s_addr = htonl(0x01010101), .sin_port = htons(443) };
        struct addrinfo endpoint = { .ai_family = AF_INET, .ai_socktype = SOCK_STREAM,
                                     .ai_addrlen = sizeof(address), .ai_addr = (struct sockaddr *)&address };
        directTCP = publicTCPConnect(&endpoint);
        configuration = publicNetworkConfig();
        dispatch_semaphore_signal(configReady);
    });

    dispatch_time_t deadline = dispatch_time(DISPATCH_TIME_NOW, 8 * NSEC_PER_SEC);
    if (dispatch_semaphore_wait(pathReady, deadline) == 0) {
        report(@"public-net path=%d reason=%d v4=%d v6=%d dns=%d wifi=%d",
               status, reason, ipv4, ipv6, dns, wifi);
    } else {
        report(@"public-net path timeout");
    }
    nw_path_monitor_cancel(monitor);
    if (dispatch_semaphore_wait(socketReady, deadline) == 0) {
        report(@"public-net resolver=%d tcp4=%d tcp6=%d", resolver, tcp4, tcp6);
    } else {
        report(@"public-net sockets timeout");
    }
    if (dispatch_semaphore_wait(configReady, deadline) == 0) {
        report(@"public-net literal_tcp4=%d config %@", directTCP, configuration);
    } else {
        report(@"public-net config timeout");
    }
}
