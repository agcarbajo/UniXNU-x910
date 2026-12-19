/* Keep only fixed service and operation labels and a numeric response status. */
#import <Foundation/Foundation.h>
#include "catalog_reference.h"
#include <dispatch/dispatch.h>

static NSString *catalogTransportTaskKey(NSString *text) {
    static NSRegularExpression *taskRE;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        taskRE = [NSRegularExpression regularExpressionWithPattern:@"^(?:AppSSO will manage )?(Task <[A-Fa-f0-9-]{36}>\\.<[0-9]{1,10}>)(?: |$)"
                                                           options:0 error:nil];
    });
    NSTextCheckingResult *task = [taskRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
    return task ? [text substringWithRange:[task rangeAtIndex:1]] : nil;
}

// A local-account fallback in a signed-out app and a StoreKit getter
// returning nil are different observations. Never include account text.
static NSString *catalogStorefrontMarker(NSString *lower) {
    if ([lower containsString:@"local account doesn't have a storefront"] ||
        [lower containsString:@"local account does not have a storefront"] ||
        [lower containsString:@"local account doesn’t have a storefront"])
        return @"local_storefront_absent";
    if ([lower containsString:@"no storefront"] || [lower containsString:@"doesn't have a storefront"] ||
        [lower containsString:@"storefront is nil"]) return @"storefront_absent";
    return nil;
}

static NSString *catalogServiceForHost(NSString *host) {
    if ([host isEqualToString:@"bag.itunes.apple.com"]) return @"bag";
    if ([host isEqualToString:@"apps.apple.com"] || [host hasSuffix:@".apps.apple.com"]) return @"appstore";
    if ([host isEqualToString:@"music.apple.com"] || [host hasSuffix:@".music.apple.com"]) return @"music";
    if ([host isEqualToString:@"books.apple.com"] || [host hasSuffix:@".books.apple.com"]) return @"books";
    if ([host isEqualToString:@"podcasts.apple.com"] || [host hasSuffix:@".podcasts.apple.com"]) return @"podcasts";
    if ([host isEqualToString:@"itunes.apple.com"] || [host hasSuffix:@".itunes.apple.com"]) return @"itunes";
    if ([host isEqualToString:@"apple.com"] || [host hasSuffix:@".apple.com"]) return @"apple_other";
    return host.length ? @"other" : @"unavailable";
}

static NSArray<NSString *> *catalogConnectionStart(NSString *text) {
    if (![text hasSuffix:@"] start"]) return nil;
    static NSRegularExpression *startRE;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        startRE = [NSRegularExpression
            regularExpressionWithPattern:@"(?:^| )\\[C([1-9][0-9]{0,9}) [A-Fa-f0-9-]{36} ([A-Za-z0-9.-]{1,253}):443(?: [^\\]]*)?\\] start$"
            options:0 error:nil];
    });
    NSTextCheckingResult *start = [startRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
    if (!start) return nil;
    NSString *host = [text substringWithRange:[start rangeAtIndex:2]].lowercaseString;
    if (![host hasSuffix:@".apple.com"]) return nil;
    return @[[text substringWithRange:[start rangeAtIndex:1]], host];
}

static NSString *catalogRouteForURL(NSString *host, NSString *path);

static NSString *catalogTransportChallenge(NSString *text) {
    NSRange requestURL = [text rangeOfString:@" Current Request URL: "];
    if (requestURL.location != NSNotFound) {
        NSString *resource = [text substringFromIndex:NSMaxRange(requestURL)];
        if (resource.length > 1600) return @"request_url_unavailable";
        NSURLComponents *url = [NSURLComponents componentsWithString:resource];
        if (![url.scheme.lowercaseString isEqualToString:@"https"] || !url.host.length) return @"request_url_unavailable";
        NSString *host = url.host.lowercaseString;
        return [NSString stringWithFormat:@"request_url service=%@ route=%@",
            catalogServiceForHost(host), catalogRouteForURL(host, url.percentEncodedPath.lowercaseString)];
    }
    if ([text containsString:@" received auth challenge {"]) return @"challenge_received";
    if ([text containsString:@" responding to auth challenge {disposition=2,"]) return @"challenge_cancelled";
    if ([text containsString:@" responding to auth challenge {"]) return @"challenge_answered";
    if ([text hasSuffix:@" cancelling"]) return @"task_cancelling";
    if ([text hasPrefix:@"AppSSO will manage "]) {
        static NSRegularExpression *recordRE;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            recordRE = [NSRegularExpression
                regularExpressionWithPattern:@"\\burl (\\S{1,1600}) code ([1-5][0-9]{2}) token "
                options:0 error:nil];
        });
        NSTextCheckingResult *record = [recordRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
        if (!record) return @"sso_manage";
        NSString *resource = [text substringWithRange:[record rangeAtIndex:1]];
        NSURLComponents *url = [NSURLComponents componentsWithString:resource];
        NSString *family = catalogServiceForHost(url.host.lowercaseString);
        return [NSString stringWithFormat:@"sso_manage status=%@ service=%@", [text substringWithRange:[record rangeAtIndex:2]], family];
    }
    if ([text containsString:@" does not have a valid challenge so canceling"]) return @"challenge_invalid";
    if ([text containsString:@" AOS authentication failed, canceling auth"]) return @"aos_cancel";
    if ([text containsString:@" performing AppSSO fallback"]) return @"sso_fallback";
    if ([text containsString:@" AppSSO default handling did not find creds"]) return @"sso_no_credentials";
    if ([text containsString:@" AppSSOProtocol received response "] && [text hasSuffix:@" canceling"]) return @"sso_cancel";
    if ([text containsString:@" finished with error ["]) {
        static NSRegularExpression *errorRE;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            errorRE = [NSRegularExpression regularExpressionWithPattern:@" finished with error \\[(-?[0-9]{1,10})\\]"
                                                                 options:0 error:nil];
        });
        NSTextCheckingResult *error = [errorRE firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
        if (error) return [NSString stringWithFormat:@"finished_with_error code=%@", [text substringWithRange:[error rangeAtIndex:1]]];
    }
    return nil;
}

static NSString *catalogRouteForURL(NSString *host, NSString *path) {
    if (!path.length) return @"unavailable";
    // These iTunes operations are named in Apple's public bag.
    if ([host isEqualToString:@"sf-api-token-service.itunes.apple.com"] &&
        [path isEqualToString:@"/apitoken"]) return @"media_token";
    if ([host isEqualToString:@"itunes.apple.com"] &&
        [@[@"/webobjects/mzstore.woa/wa/availablestorefronts", @"/webobjects/mzstore.woa/wa/firstlaunch",
           @"/webobjects/mzstore.woa/wa/newipoduser", @"/webobjects/mzstore.woa/wa/pandastorefront"] containsObject:path]) {
        return @"storefront";
    }
    if ([path containsString:@"mediatoken"] || [path containsString:@"media-token"]) return @"media_token";
    if ([path containsString:@"deviceinfo"] || [path containsString:@"device-info"]) return @"device_info";
    if ([path hasPrefix:@"/bag"] || [path containsString:@"/bag/"]) return @"bag";
    if ([path containsString:@"/catalog/"] || [path containsString:@"/storeplatform/"] ||
        [path containsString:@"/mzstoreplatform.woa/"]) return @"catalog";
    if ([path containsString:@"/mzstore.woa/"]) return @"mzstore";
    if ([path hasPrefix:@"/commerce/"] || [path containsString:@"/mzfinance.woa/"]) return @"commerce";
    return @"other";
}

struct x910_catalog_status {
    NSString *service;
    NSString *route;
    NSString *origin;
    NSUInteger endpoint;
    NSInteger status;
    BOOL publishedOrigin;
    BOOL publishedPath;
    NSUInteger peer;
    NSUInteger punctuationCandidate;
};

static NSSet<NSString *> *gCatalogPublicOrigins;
static NSSet<NSString *> *gCatalogPublicURLs;

static void catalogCollectPublicURLs(id value, NSMutableSet<NSString *> *origins, NSMutableSet<NSString *> *urls, NSUInteger depth) {
    if (depth == 16) return;
    if ([value isKindOfClass:NSDictionary.class]) {
        for (id child in [value allValues]) catalogCollectPublicURLs(child, origins, urls, depth + 1);
    } else if ([value isKindOfClass:NSArray.class]) {
        for (id child in value) catalogCollectPublicURLs(child, origins, urls, depth + 1);
    } else if ([value isKindOfClass:NSString.class] && [value hasPrefix:@"https://"]) {
        NSURLComponents *url = [NSURLComponents componentsWithString:value];
        NSString *host = url.host.lowercaseString;
        if ([catalogServiceForHost(host) isEqualToString:@"itunes"] && url.percentEncodedPath.length &&
            !url.user && !url.password && !url.port) {
            [origins addObject:host];
            [urls addObject:[host stringByAppendingString:url.percentEncodedPath]];
        }
    }
}

static NSDictionary *catalogPublicBagDictionary(NSData *data) {
    if (!data.length || data.length > 512 * 1024) return nil;
    id plist = [NSPropertyListSerialization propertyListWithData:data options:0 format:NULL error:NULL];
    if (!plist) {
        // The public bag may put the standard plist inside iTunes' XML envelope.
        NSString *xml = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        if (![xml containsString:@"<Document xmlns=\"http://www.apple.com/itms/\">"]) return nil;
        NSRange start = [xml rangeOfString:@"<plist "];
        NSRange end = [xml rangeOfString:@"</plist>" options:NSBackwardsSearch];
        if (start.location == NSNotFound || end.location == NSNotFound || start.location >= end.location) return nil;
        NSRange body = NSMakeRange(start.location, NSMaxRange(end) - start.location);
        NSData *inner = [[xml substringWithRange:body] dataUsingEncoding:NSUTF8StringEncoding];
        plist = [NSPropertyListSerialization propertyListWithData:inner options:0 format:NULL error:NULL];
    }
    return [plist isKindOfClass:NSDictionary.class] ? plist : nil;
}

static NSString *catalogPublicRegion(NSDictionary *bag, NSString *header) {
    NSString *headerLabel = @"unavailable";
    if ([header isKindOfClass:NSString.class] && header.length) {
        NSString *store = [header componentsSeparatedByCharactersInSet:
            [NSCharacterSet characterSetWithCharactersInString:@"-,"]].firstObject;
        headerLabel = [store isEqualToString:@"143454"] ? @"es" :
                      [store isEqualToString:@"143441"] ? @"us" : @"other";
    }
    id country = bag[@"currentStorefrontCountryCodeISO3A"];
    NSString *bodyLabel = @"unavailable";
    if ([country isKindOfClass:NSString.class] && [country length] == 3) {
        bodyLabel = [country isEqualToString:@"ESP"] ? @"es" :
                    [country isEqualToString:@"USA"] ? @"us" : @"other";
    }
    return [NSString stringWithFormat:@"public_header=%@ public_body=%@", headerLabel, bodyLabel];
}

static NSUInteger catalogLoadPublicBag(NSDictionary *plist) {
    if (!plist) return 0;
    NSMutableSet<NSString *> *origins = [NSMutableSet set];
    NSMutableSet<NSString *> *urls = [NSMutableSet set];
    catalogCollectPublicURLs(plist, origins, urls, 0);
    if (!urls.count) return 0;
    @synchronized (NSProcessInfo.processInfo) {
        gCatalogPublicOrigins = [origins copy];
        gCatalogPublicURLs = [urls copy];
    }
    return urls.count;
}

static NSString *catalogPublicOrigin(NSString *host) {
    if ([host isEqualToString:@"sf-api-token-service.itunes.apple.com"]) return @"token";
    if ([host isEqualToString:@"client-api.itunes.apple.com"]) return @"lookup";
    if ([host isEqualToString:@"bag.itunes.apple.com"]) return @"bag";
    if ([host isEqualToString:@"itunes.apple.com"]) return @"itunes_root";
    if ([host isEqualToString:@"buy.itunes.apple.com"] || [host hasSuffix:@"-buy.itunes.apple.com"]) return @"buy";
    if ([host isEqualToString:@"search.itunes.apple.com"] || [host isEqualToString:@"se2.itunes.apple.com"] ||
        [host isEqualToString:@"se-edge.itunes.apple.com"]) return @"search";
    if ([host isEqualToString:@"amp-account.itunes.apple.com"]) return @"account";
    if ([host isEqualToString:@"bookkeeper.itunes.apple.com"] || [host isEqualToString:@"sync.itunes.apple.com"]) return @"library";
    return @"other";
}

static struct x910_catalog_status x910AMSCatalogStatus(NSString *text) {
    if (![text containsString:@"AMSStatusCode"]) return (struct x910_catalog_status){};
    static NSRegularExpression *statusRE;
    static NSRegularExpression *urlRE;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        statusRE = [NSRegularExpression regularExpressionWithPattern:@"\\bAMSStatusCode[ =:]+([1-5][0-9]{2})\\b" options:0 error:nil];
        urlRE = [NSRegularExpression
            regularExpressionWithPattern:@"\\bAMSURL[ =:]+(?:[\"<]?https://([A-Za-z0-9.-]+)(/[^?#;\\s\">]*)?(?=[?#;\\s\">]|$))?"
            options:0 error:nil];
    });
    NSRange span = NSMakeRange(0, text.length);
    NSArray<NSTextCheckingResult *> *statuses = [statusRE matchesInString:text options:0 range:span];
    if (statuses.count != 1) return (struct x910_catalog_status){};
    NSInteger code = [[text substringWithRange:[statuses[0] rangeAtIndex:1]] integerValue];

    // Nested errors can describe different requests. Do not bind an
    // HTTP status to one of multiple URL fields.
    NSArray<NSTextCheckingResult *> *urls = [urlRE matchesInString:text options:0 range:span];
    if (urls.count != 1 || [urls[0] rangeAtIndex:1].location == NSNotFound) {
        return (struct x910_catalog_status){@"unavailable", @"unavailable", @"unavailable", 0, code, NO, NO, 0, 0};
    }
    NSString *host = [text substringWithRange:[urls[0] rangeAtIndex:1]].lowercaseString;
    NSRange pathRange = [urls[0] rangeAtIndex:2];
    NSString *path = pathRange.location == NSNotFound ? nil : [text substringWithRange:pathRange];
    NSString *service = catalogServiceForHost(host);
    NSUInteger endpoint = [service isEqualToString:@"itunes"] ? catalogEndpointOrdinal(host, path) : 0;
    NSUInteger peer = endpoint ? catalogOrdinal(host, YES) : 0;
    NSUInteger alternative = 0;
    // Unquoted NSError fields can end with dictionary punctuation. Keep the
    // literal match separate: a comma or ')' can also be a valid path byte.
    if (endpoint && path.length > 1) {
        NSRange hostRange = [urls[0] rangeAtIndex:1];
        NSRange prefix = NSMakeRange(urls[0].range.location, hostRange.location - urls[0].range.location);
        NSString *field = [text substringWithRange:prefix];
        NSUInteger end = NSMaxRange(pathRange);
        if (![field containsString:@"\""] && ![field containsString:@"<"] &&
            (end == text.length || [[NSCharacterSet whitespaceAndNewlineCharacterSet]
                                      characterIsMember:[text characterAtIndex:end]])) {
            NSCharacterSet *closers = [NSCharacterSet characterSetWithCharactersInString:@",})]"];
            NSUInteger length = path.length;
            while (length > 1 && [closers characterIsMember:[path characterAtIndex:length-1]]) --length;
            if (length != path.length)
                alternative = catalogEndpointOrdinal(host, [path substringToIndex:length]);
        }
    }
    BOOL publishedOrigin;
    BOOL publishedPath;
    @synchronized (NSProcessInfo.processInfo) {
        publishedOrigin = [gCatalogPublicOrigins containsObject:host];
        publishedPath = path.length && [gCatalogPublicURLs containsObject:[host stringByAppendingString:path]];
    }
    return (struct x910_catalog_status){service, catalogRouteForURL(host, path.lowercaseString),
        catalogPublicOrigin(host), endpoint, code, publishedOrigin, publishedPath, peer, alternative};
}
