#pragma once
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>

// Ordinals are local to the current process. The two namespaces are independent.
static NSUInteger catalogOrdinal(NSString *key, BOOL origin) {
    if (!key.length) return 0;
    // Keep a small in-memory map for comparisons across snapshots of this boot.
    // The host and path stay in the helper. URL parameters never enter the map.
    static NSMutableDictionary<NSString *, NSNumber *> *hosts, *paths;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ hosts = [NSMutableDictionary dictionary]; paths = [NSMutableDictionary dictionary]; });
    NSMutableDictionary *endpoints = origin ? hosts : paths;
    @synchronized(endpoints) {
        NSNumber *known = endpoints[key];
        if (!known && endpoints.count < 64) {
            known = @(endpoints.count + 1);
            endpoints[key] = known;
        }
        return known.unsignedIntegerValue;
    }
}

static NSUInteger catalogEndpointOrdinal(NSString *host, NSString *path) {
    if (!host.length || ![path hasPrefix:@"/"]) return 0;
    return catalogOrdinal([host stringByAppendingString:path], NO);
}

// Compare only a fixed public configuration key's HTTPS origin and path.
// Never fetch the URL or export it, its parameters or any response material.
static inline NSString *catalogConfigurationReference(id value) {
    if (![value isKindOfClass:NSURL.class]) return nil;
    NSURLComponents *url = [NSURLComponents componentsWithURL:value resolvingAgainstBaseURL:NO];
    NSString *host = url.host.lowercaseString;
    if (![url.scheme.lowercaseString isEqualToString:@"https"] || url.user || url.password ||
        url.port || !([host hasSuffix:@".itunes.apple.com"] || [host isEqualToString:@"itunes.apple.com"])) return nil;
    NSUInteger endpoint = catalogEndpointOrdinal(host, url.percentEncodedPath);
    NSUInteger peer = catalogOrdinal(host, YES);
    if (!peer || !endpoint) return nil;
    return [NSString stringWithFormat:@"peer=%lu endpoint=%lu", (unsigned long)peer, (unsigned long)endpoint];
}
