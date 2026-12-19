/* Original AMS framework, public configuration lookup only. No values logged. */
#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>
#include <unistd.h>
#include "catalog_reference.h"

static NSMutableDictionary *gAMSBagProbe;
static int gAMSBagProbeActive;
static uint64_t gAMSBagProbeStart;
static id gAMSBagObject;
static id gAMSBagValueObject;
static NSMutableDictionary *gAMSUAProbe;
static int gAMSUAActive;

static NSString *gStorefrontStatus;
static int gStorefrontProbeActive;
static NSString *gStoreAccountTypes;
static int gStoreAccountTypesActive;

// StoreKit's public storefront getter can run before any transaction or sign-in.
static NSString *storefrontStatus(void) {
    @try {
        dlopen("/System/Library/Frameworks/StoreKit.framework/StoreKit", RTLD_LAZY);
        Class queueClass = NSClassFromString(@"SKPaymentQueue");
        SEL defaultQueue = NSSelectorFromString(@"defaultQueue");
        SEL storefrontSelector = NSSelectorFromString(@"storefront");
        SEL countryCode = NSSelectorFromString(@"countryCode");
        if (![queueClass respondsToSelector:defaultQueue]) return @"framework_unavailable";
        id queue = ((id (*)(id, SEL))objc_msgSend)(queueClass, defaultQueue);
        if (![queue respondsToSelector:storefrontSelector]) return @"getter_unavailable";
        id storefront = ((id (*)(id, SEL))objc_msgSend)(queue, storefrontSelector);
        if (!storefront) return @"absent";
        if ([storefront respondsToSelector:countryCode]) {
            NSString *country = ((id (*)(id, SEL))objc_msgSend)(storefront, countryCode);
            if ([country isEqualToString:@"ESP"]) return @"available_es";
        }
        return @"available";
    } @catch (NSException *exception) {
        return @"objc_exception";
    }
}

static void storefrontProbeStart(void) {
    if (!__sync_bool_compare_and_swap(&gStorefrontProbeActive, 0, 1)) {
        report(@"storefront_probe already_active");
        return;
    }
    @synchronized (NSProcessInfo.processInfo) { gStorefrontStatus = @"pending"; }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        NSString *status = storefrontStatus();
        @synchronized (NSProcessInfo.processInfo) { gStorefrontStatus = status; }
        __atomic_store_n(&gStorefrontProbeActive, 0, __ATOMIC_RELEASE);
    });
    report(@"storefront_probe started");
}

static void storefrontProbeState(void) {
    NSString *status;
    @synchronized (NSProcessInfo.processInfo) { status = gStorefrontStatus; }
    report(@"storefront_probe state=%@", status ?: @"not_started");
}

// Query schema entries only. Never enumerate accounts or read their properties.
static void storeAccountTypesStart(void) {
    if (!__sync_bool_compare_and_swap(&gStoreAccountTypesActive, 0, 1)) {
        report(@"store_account_types already_active");
        return;
    }
    @synchronized (NSProcessInfo.processInfo) { gStoreAccountTypes = @"pending"; }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        NSString *status = @"framework_unavailable";
        @try {
            dlopen("/System/Library/Frameworks/Accounts.framework/Accounts", RTLD_LAZY);
            id store = [NSClassFromString(@"ACAccountStore") new];
            SEL typeForIdentifier = NSSelectorFromString(@"accountTypeWithAccountTypeIdentifier:");
            if ([store respondsToSelector:typeForIdentifier]) {
                id (*getType)(id, SEL, id) = (id (*)(id, SEL, id))objc_msgSend;
                BOOL commerce = getType(store, typeForIdentifier, @"com.apple.account.iTunesStore") != nil;
                BOOL cloud = getType(store, typeForIdentifier, @"com.apple.account.iCloud") != nil;
                status = [NSString stringWithFormat:@"complete commerce=%d cloud=%d", commerce, cloud];
            }
        } @catch (NSException *exception) { status = @"objc_exception"; }
        @synchronized (NSProcessInfo.processInfo) { gStoreAccountTypes = status; }
        __atomic_store_n(&gStoreAccountTypesActive, 0, __ATOMIC_RELEASE);
    });
    report(@"store_account_types started");
}

static void storeAccountTypesState(void) {
    NSString *status;
    @synchronized (NSProcessInfo.processInfo) { status = gStoreAccountTypes; }
    report(@"store_account_types state=%@", status ?: @"not_started");
}

static const char *amsProbeType(const char *s) {
    while (s && *s && strchr("rnNoORV", *s)) ++s;
    return s;
}
static BOOL amsProbeObjectMethod(id target, SEL selector, NSUInteger count) {
    if (![target respondsToSelector:selector]) return NO;
    NSMethodSignature *sig = [target methodSignatureForSelector:selector];
    return sig && sig.numberOfArguments == count && amsProbeType(sig.methodReturnType)[0] == '@';
}
static void amsProbePhase(NSString *phase) {
    @synchronized(gAMSBagProbe) { gAMSBagProbe[@"phase"] = phase; }
}
static void amsBagProbeState(void) {
    if (!gAMSBagProbe) { report(@"amsbag no probe"); return; }
    NSDictionary *copy; @synchronized(gAMSBagProbe) { copy=[gAMSBagProbe copy]; }
    mach_timebase_info_data_t tb = {}; mach_timebase_info(&tb);
    uint64_t ticks = mach_absolute_time() - gAMSBagProbeStart;
    double seconds = tb.denom ? ((double)ticks * tb.numer / tb.denom / 1e9) : 0;
    report(@"amsbag phase=%@ active=%d elapsed=%.1f value=%d error=%d domain=%@ code=%ld",
        copy[@"phase"], __atomic_load_n(&gAMSBagProbeActive,__ATOMIC_ACQUIRE),seconds,
        [copy[@"value"] boolValue],[copy[@"error"] boolValue],copy[@"domain"] ?: @"none",(long)[copy[@"code"] integerValue]);
    if (copy[@"reference"]) report(@"amsbag reference %@", copy[@"reference"]);
    if (copy[@"region"]) report(@"amsbag store_region=%@", copy[@"region"]);
}
static void amsBagProbeMetadata(void) {
    dlopen("/System/Library/PrivateFrameworks/AppleMediaServices.framework/AppleMediaServices", RTLD_NOW);
    Class cls=NSClassFromString(@"AMSBag");
    report(@"amsbag class_available=%d",cls!=Nil);
    for (NSString *name in @[@"bagForProfile:profileVersion:",@"bag"]) {
        Method m=class_getClassMethod(cls,NSSelectorFromString(name));
        report(@"amsbag class_method=%@ types=%s",name,m?method_getTypeEncoding(m):"missing");
    }
    for (NSString *className in @[@"AMSBag",@"AMSBagValue",@"AMSPromise"]) {
        Class c=NSClassFromString(className);
        for (NSString *name in @[@"URLForKey:",@"valuePromise",@"valueWithError:",@"resultWithError:"]) {
            Method m=class_getInstanceMethod(c,NSSelectorFromString(name));
            if(m) report(@"amsbag instance_class=%@ method=%@ types=%s",className,name,method_getTypeEncoding(m));
        }
    }
}
typedef enum {
    X910BagMusicConfig,
    X910BagSigningConfig,
    X910BagTokenSetup,
    X910BagMescalCertificate,
    X910BagMescalSetup,
    X910BagAppStoreRegion,
    X910BagAppStoreDirectory,
    X910BagAppStoreIdentifier,
    X910BagMusicDirectory,
    X910BagMusicIdentifier
} X910BagProbe;

static void amsBagProbeStart(X910BagProbe probe) {
    if (!__sync_bool_compare_and_swap(&gAMSBagProbeActive,0,1)) { report(@"amsbag already active"); return; }
    gAMSBagProbe=[NSMutableDictionary dictionaryWithObject:@"waiting_main_queue" forKey:@"phase"];
    gAMSBagProbeStart=mach_absolute_time();
    dispatch_async(dispatch_get_main_queue(), ^{
        amsProbePhase(@"main_queue_ready");
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0), ^{
            @autoreleasepool { @try {
                dlopen("/System/Library/PrivateFrameworks/AppleMediaServices.framework/AppleMediaServices",RTLD_NOW);
                Class cls=NSClassFromString(@"AMSBag");
                if (!cls) { amsProbePhase(@"framework_unavailable"); goto finish; }
                id bag=nil; SEL factory=NSSelectorFromString(@"bagForProfile:profileVersion:");
                amsProbePhase(@"creating_original_bag");
                BOOL mescal = probe == X910BagMescalCertificate || probe == X910BagMescalSetup;
                BOOL configuration = mescal || probe == X910BagSigningConfig || probe == X910BagTokenSetup;
                if (configuration) {
                    Class tokenService=NSClassFromString(mescal ? @"AMSMescal" : @"AMSMediaTokenService");
                    SEL originalFactory=NSSelectorFromString(@"createBagForSubProfile");
                    if (!amsProbeObjectMethod(tokenService,originalFactory,2)) {
                        amsProbePhase(@"token_profile_factory_unavailable"); goto finish;
                    }
                    bag=((id(*)(id,SEL))objc_msgSend)(tokenService,originalFactory);
                } else if (amsProbeObjectMethod(cls,factory,4)) {
                    NSMethodSignature *sig=[cls methodSignatureForSelector:factory];
                    const char *profile=amsProbeType([sig getArgumentTypeAtIndex:2]);
                    const char *version=amsProbeType([sig getArgumentTypeAtIndex:3]);
                    if (profile[0]!='@') { amsProbePhase(@"unsupported_factory_abi"); goto finish; }
                    BOOL appStore = probe == X910BagAppStoreRegion || probe == X910BagAppStoreDirectory ||
                                    probe == X910BagAppStoreIdentifier;
                    NSString *name = appStore ? @"AppStore" : @"Music";
                    if (version[0]=='@') bag=((id(*)(id,SEL,id,id))objc_msgSend)(cls,factory,name,@"1");
                    else if (version[0]=='Q') bag=((id(*)(id,SEL,id,uint64_t))objc_msgSend)(cls,factory,name,1);
                    else { amsProbePhase(@"unsupported_version_abi"); goto finish; }
                } else if (probe == X910BagMusicConfig && amsProbeObjectMethod(cls,NSSelectorFromString(@"bag"),2)) {
                    bag=((id(*)(id,SEL))objc_msgSend)(cls,NSSelectorFromString(@"bag"));
                } else { amsProbePhase(@"factory_unavailable"); goto finish; }
                if (!bag) { amsProbePhase(@"factory_nil"); goto finish; }
                @synchronized(gAMSBagProbe) { gAMSBagObject=bag; }
                amsProbePhase(@"original_bag_ready");
                BOOL identifier = probe == X910BagAppStoreIdentifier || probe == X910BagMusicIdentifier;
                BOOL stringLookup = identifier || probe == X910BagAppStoreRegion;
                SEL lookup=NSSelectorFromString(stringLookup ? @"stringForKey:" : @"URLForKey:");
                if (!amsProbeObjectMethod(bag,lookup,3) || amsProbeType([[bag methodSignatureForSelector:lookup] getArgumentTypeAtIndex:2])[0]!='@') {
                    amsProbePhase(@"lookup_abi_unavailable"); goto finish;
                }
                // Reads one public configuration value under the original bag profile.
                NSString *key = @"bag-url";
                if (configuration) key = (probe == X910BagTokenSetup || probe == X910BagMescalSetup)
                    ? @"sign-sap-setup" : @"sign-sap-setup-cert";
                if (probe == X910BagAppStoreRegion) key = @"currentStorefrontCountryCodeISO3A";
                if (probe == X910BagAppStoreDirectory || probe == X910BagMusicDirectory) key = @"available-storefronts";
                if (identifier) key = @"storeFrontId";
                id item=((id(*)(id,SEL,id))objc_msgSend)(bag,lookup,key);
                if (!item) { amsProbePhase(@"bag_value_nil"); goto finish; }
                @synchronized(gAMSBagProbe) { gAMSBagValueObject=item; }
                SEL reader=NULL;
                for (NSString *name in @[@"valueWithError:",@"resultWithError:"]) {
                    SEL candidate=NSSelectorFromString(name);
                    if (amsProbeObjectMethod(item,candidate,3) &&
                        strcmp(amsProbeType([[item methodSignatureForSelector:candidate] getArgumentTypeAtIndex:2]),"^@")==0) {reader=candidate;break;}
                }
                if (!reader && amsProbeObjectMethod(item,NSSelectorFromString(@"valuePromise"),2)) {
                    item=((id(*)(id,SEL))objc_msgSend)(item,NSSelectorFromString(@"valuePromise"));
                    for (NSString *name in @[@"valueWithError:",@"resultWithError:"]) {
                        SEL candidate=NSSelectorFromString(name);
                        if (amsProbeObjectMethod(item,candidate,3) &&
                            strcmp(amsProbeType([[item methodSignatureForSelector:candidate] getArgumentTypeAtIndex:2]),"^@")==0) {reader=candidate;break;}
                    }
                }
                if (!reader) { amsProbePhase(@"reader_abi_unavailable"); goto finish; }
                amsProbePhase(@"waiting_original_value");
                NSError *__autoreleasing error=nil;
                id value=((id(*)(id,SEL,NSError *__autoreleasing *))objc_msgSend)(item,reader,&error);
                NSString *domain=@"other";
                for(NSString *allowed in @[NSURLErrorDomain,NSCocoaErrorDomain,@"AMSErrorDomain",@"AMSBagErrorDomain"])
                    if([error.domain isEqualToString:allowed]) domain=allowed;
                @synchronized(gAMSBagProbe) {
                    gAMSBagProbe[@"value"]=@(value!=nil);gAMSBagProbe[@"error"]=@(error!=nil);
                    gAMSBagProbe[@"domain"]=error?domain:@"none";gAMSBagProbe[@"code"]=@(error.code);
                    if (configuration && !error) {
                        NSString *reference = catalogConfigurationReference(value);
                        if (reference) gAMSBagProbe[@"reference"] = reference;
                    }
                    if (identifier && !error && [value isKindOfClass:NSString.class]) {
                        gAMSBagProbe[@"region"] = [value isEqualToString:@"143454"] ? @"es" :
                                                 [value isEqualToString:@"143441"] ? @"us" : @"other";
                    }
                }
                if (probe == X910BagAppStoreRegion) {
                    BOOL isCountry = [value isKindOfClass:NSString.class] && [value length] == 3;
                    report(@"appstore_bag_region available=%d matches_es=%d", isCountry,
                           isCountry && [value isEqualToString:@"ESP"]);
                }
                amsProbePhase(error?@"finished_error":value?@"finished_value":@"finished_nil");
            } @catch(NSException *exception) { amsProbePhase(@"objc_exception"); }
            }
finish:
            __atomic_store_n(&gAMSBagProbeActive,0,__ATOMIC_RELEASE);
        });
    });
    if (probe == X910BagSigningConfig) report(@"amsbag started profile=native_media_token key=signing_certificate_url");
    else if (probe == X910BagTokenSetup) report(@"amsbag started profile=native_media_token key=setup_url");
    else if (probe == X910BagMescalCertificate) report(@"amsbag started profile=native_mescal key=signing_certificate_url");
    else if (probe == X910BagMescalSetup) report(@"amsbag started profile=native_mescal key=setup_url");
    else if (probe == X910BagAppStoreRegion) report(@"amsbag started profile=AppStore version=1 key=public_country");
    else if (probe == X910BagAppStoreDirectory) report(@"amsbag started profile=AppStore version=1 key=directory");
    else if (probe == X910BagAppStoreIdentifier) report(@"amsbag started profile=AppStore version=1 key=store_region");
    else if (probe == X910BagMusicDirectory) report(@"amsbag started profile=Music version=1 key=directory");
    else if (probe == X910BagMusicIdentifier) report(@"amsbag started profile=Music version=1 key=store_region");
    else report(@"amsbag started profile=Music version=1 key=public_config");
}

@protocol X910MescalInitializer
- (instancetype)initWithMescalType:(NSUInteger)type logKey:(NSString *)key error:(NSError **)error;
@end

// Initialize the original object without requesting a signature. Report only
// fixed error classes. The helper retains its normal authorization.
static int gAMSMescalInitActive;
static NSString *gAMSMescalInitResult;
static void amsMescalInitState(void) {
    NSString *result;
    @synchronized(NSProcessInfo.processInfo) { result=gAMSMescalInitResult; }
    report(@"amsmescal active=%d %@", __atomic_load_n(&gAMSMescalInitActive,__ATOMIC_ACQUIRE), result ?: @"not_started");
}
static void amsMescalInitStartScoped(BOOL traceTransport) {
    if (!__sync_bool_compare_and_swap(&gAMSMescalInitActive,0,1)) { report(@"amsmescal already_active"); return; }
    @synchronized(NSProcessInfo.processInfo) { gAMSMescalInitResult=@"pending"; }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0), ^{
        NSString *result=@"unsupported_abi";
        @try {
            dlopen("/System/Library/PrivateFrameworks/AppleMediaServices.framework/AppleMediaServices",RTLD_NOW);
            Class cls=NSClassFromString(@"AMSMescalFairPlay");
            Method method=class_getInstanceMethod(cls,@selector(initWithMescalType:logKey:error:));
            NSMethodSignature *sig=method ? [NSMethodSignature signatureWithObjCTypes:method_getTypeEncoding(method)] : nil;
            if (sig.numberOfArguments==5 && amsProbeType(sig.methodReturnType)[0]=='@' &&
                strchr("Qq",amsProbeType([sig getArgumentTypeAtIndex:2])[0]) &&
                amsProbeType([sig getArgumentTypeAtIndex:3])[0]=='@' &&
                !strcmp(amsProbeType([sig getArgumentTypeAtIndex:4]),"^@")) {
                NSError *error=nil;
                const char *scope="kern.x910_mescal_trace_control";
                uint32_t flag=1;
                BOOL armed=traceTransport && sysctlbyname(scope,NULL,NULL,&flag,sizeof(flag))==0;
                id object=nil;
                @try {
                    object=[(id<X910MescalInitializer>)[cls alloc] initWithMescalType:0 logKey:@"X910 diagnostic" error:&error];
                } @finally {
                    if (armed) {
                        flag=0;
                        const int stop=sysctlbyname(scope,NULL,NULL,&flag,sizeof(flag));
                        report(@"amsmescal transport_scope=%d",stop==0);
                    }
                }
                if (object) result=@"initialized";
                else if (!error) result=@"nil_without_error";
                else {
                    NSString *domain=[error.domain isEqualToString:@"AMSErrorDomain"] ? @"AMSErrorDomain" : @"other";
                    id nativeReason=error.userInfo[@"AMSFailureReason"];
                    NSString *reason=[nativeReason isKindOfClass:NSString.class] ? nativeReason : error.localizedFailureReason ?: @"";
                    NSString *stage=@"unclassified";
                    if ([reason containsString:@"Failed to fetch hardware info"]) stage=@"hardware_info";
                    result=[NSString stringWithFormat:@"failed stage=%@ domain=%@ code=%ld",stage,domain,(long)error.code];
                    if ([reason hasPrefix:@"SAPInit failed:"]) {
                        NSScanner *scan=[NSScanner scannerWithString:[reason substringFromIndex:@"SAPInit failed:".length]];
                        long long nativeCode=0;
                        result=[NSString stringWithFormat:@"failed stage=sap_init domain=%@ code=%ld",domain,(long)error.code];
                        if ([scan scanLongLong:&nativeCode] && scan.isAtEnd && nativeCode>=INT32_MIN && nativeCode<=INT32_MAX)
                            result=[result stringByAppendingFormat:@" native_status=%lld",nativeCode];
                    }
                }
            }
        } @catch (NSException *exception) { result=@"objc_exception"; }
        @synchronized(NSProcessInfo.processInfo) { gAMSMescalInitResult=result; }
        __atomic_store_n(&gAMSMescalInitActive,0,__ATOMIC_RELEASE);
    });
    report(@"amsmescal started");
}

static void amsMescalInitStart(void) {
    amsMescalInitStartScoped(YES);
}

// The root and mobile children run the same signed helper in fresh processes.
// They only initialize the original object. No signing or account API is used.
// Return a small fixed result via the exit status, without an OSLog observer.
static NSArray<NSString *> *amsInitializerStates(void) {
    return @[@"initialized", @"hardware_info_12", @"sap_init", @"unsupported_abi",
             @"objc_exception", @"nil_without_error", @"other_failure", @"callback_timeout"];
}
static NSString *amsInitializerChild(void) {
    amsMescalInitStartScoped(NO);
    NSTimeInterval deadline = NSProcessInfo.processInfo.systemUptime + 7;
    while (__atomic_load_n(&gAMSMescalInitActive, __ATOMIC_ACQUIRE)) {
        if (NSProcessInfo.processInfo.systemUptime >= deadline) return @"callback_timeout";
        if (CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, true) == kCFRunLoopRunFinished) usleep(10000);
    }
    NSString *result;
    @synchronized (NSProcessInfo.processInfo) { result=gAMSMescalInitResult; }
    if ([result isEqualToString:@"failed stage=hardware_info domain=AMSErrorDomain code=12"])
        return @"hardware_info_12";
    if ([result hasPrefix:@"failed stage=sap_init "]) return @"sap_init";
    if (result && [amsInitializerStates() containsObject:result]) return result;
    return @"other_failure";
}

static void amsBagProbeDetail(void) {
    id bag, item; @synchronized(gAMSBagProbe) { bag=gAMSBagObject;item=gAMSBagValueObject; }
    for (NSString *name in @[@"isLoaded",@"isExpired"]) {
        SEL sel=NSSelectorFromString(name);NSMethodSignature *sig=[bag methodSignatureForSelector:sel];
        const char *ret=amsProbeType(sig.methodReturnType);
        if ([bag respondsToSelector:sel] && sig.numberOfArguments==2 && ret && (ret[0]=='B'||ret[0]=='c'))
            report(@"amsbag flag=%@ value=%d",name,((BOOL(*)(id,SEL))objc_msgSend)(bag,sel));
    }
    id source=nil;SEL getSource=NSSelectorFromString(@"dataSource");
    if (amsProbeObjectMethod(bag,getSource,2)) source=((id(*)(id,SEL))objc_msgSend)(bag,getSource);
    report(@"amsbag source_class=%@ value_class=%@",source?NSStringFromClass([source class]):@"none",item?NSStringFromClass([item class]):@"none");
    if(source) {
        unsigned count=0;Method *methods=class_copyMethodList([source class],&count);
        unsigned shown=0;
        for(unsigned i=0;i<count && shown<24;++i) {
            NSString *name=NSStringFromSelector(method_getName(methods[i]));
            if ([name localizedCaseInsensitiveContainsString:@"load"] || [name localizedCaseInsensitiveContainsString:@"promise"] || [name isEqualToString:@"currentLoadTask"])
                { report(@"amsbag source_method=%@ types=%s",name,method_getTypeEncoding(methods[i]));++shown; }
        }
        free(methods);
    }
}
static void amsUAProbeState(void) {
    if(!gAMSUAProbe){report(@"amsua no probe");return;}
    NSDictionary *copy;@synchronized(gAMSUAProbe){copy=[gAMSUAProbe copy];}
    report(@"amsua phase=%@ active=%d component_present=%d",copy[@"phase"],__atomic_load_n(&gAMSUAActive,__ATOMIC_ACQUIRE),[copy[@"present"] boolValue]);
}
static void amsUAProbeStart(void) {
    if(!__sync_bool_compare_and_swap(&gAMSUAActive,0,1)){report(@"amsua already active");return;}
    gAMSUAProbe=[NSMutableDictionary dictionaryWithObject:@"queued" forKey:@"phase"];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0), ^{
        @autoreleasepool { @try {
            Class cls=NSClassFromString(@"AMSUserAgent");id ua=cls?[cls new]:nil;
            SEL sel=NSSelectorFromString(@"_sharedComponentFairPlayDeviceType");
            if(!amsProbeObjectMethod(ua,sel,2)) {
                @synchronized(gAMSUAProbe){gAMSUAProbe[@"phase"]=@"selector_unavailable";}
            } else {
                @synchronized(gAMSUAProbe){gAMSUAProbe[@"phase"]=@"waiting_original_device_component";}
                id component=((id(*)(id,SEL))objc_msgSend)(ua,sel);
                @synchronized(gAMSUAProbe){gAMSUAProbe[@"present"]=@(component!=nil);gAMSUAProbe[@"phase"]=@"finished";}
            }
        } @catch(NSException *exception){@synchronized(gAMSUAProbe){gAMSUAProbe[@"phase"]=@"objc_exception";}} }
        __atomic_store_n(&gAMSUAActive,0,__ATOMIC_RELEASE);
    });
    report(@"amsua started original_device_component_read_only");
}

// Identify only a known service targeted by an in-flight synchronous Mach call
// in a fixed allowlist of diagnostic subjects. No message data or port names
// are emitted. Cross-task comparisons require existing task-port authorization.
static pid_t pidByName(const char *want);
static void amsProbeIPCService(NSString *subject) {
#if defined(__arm64__)
    if (![ @[@"helper", @"Music", @"AppStore", @"locationd"] containsObject:subject]) {report(@"amsipc rejected subject");return;}
    mach_port_t task=mach_task_self();BOOL ownedTask=NO;
    if (![subject isEqualToString:@"helper"]) {
        pid_t pid=pidByName(subject.UTF8String);
        if(!pid){report(@"amsipc subject=%@ absent",subject);return;}
        kern_return_t kr=task_for_pid(mach_task_self(),pid,&task);
        if(kr!=KERN_SUCCESS){report(@"amsipc subject=%@ control_denied=%d",subject,kr);return;}
        ownedTask=YES;
    }
    const char *services[]={"com.apple.fairplayd","com.apple.fairplayd.versioned","com.apple.fairplayd.xpc","com.apple.unfreed","com.apple.locationd.synchronous","com.apple.locationd.registration","com.apple.itunesstored","com.apple.amsaccountsd"};
    enum { NSERVICES=sizeof(services)/sizeof(services[0]) };
    mach_port_t known[NSERVICES]={};mach_port_t bootstrap=MACH_PORT_NULL;
    if(task_get_bootstrap_port(task,&bootstrap)!=KERN_SUCCESS){if(ownedTask)mach_port_deallocate(mach_task_self(),task);report(@"amsipc bootstrap unavailable");return;}
    typedef kern_return_t (*Lookup)(mach_port_t,const char *,mach_port_t *);
    Lookup lookup=(Lookup)dlsym(RTLD_DEFAULT,"bootstrap_look_up");
    if(!lookup){mach_port_deallocate(mach_task_self(),bootstrap);if(ownedTask)mach_port_deallocate(mach_task_self(),task);report(@"amsipc lookup unavailable");return;}
    for(unsigned i=0;i<NSERVICES;++i)lookup(bootstrap,services[i],&known[i]);
    thread_act_array_t threads=NULL;mach_msg_type_number_t count=0;unsigned matches=0;
    if(task_threads(task,&threads,&count)==KERN_SUCCESS) {
        for(unsigned i=0;i<count && i<128;++i) {
            arm_thread_state64_t st={};mach_msg_type_number_t sc=ARM_THREAD_STATE64_COUNT;
            if(thread_get_state(threads[i],ARM_THREAD_STATE64,(thread_state_t)&st,&sc)!=KERN_SUCCESS)continue;
            Dl_info info={};uintptr_t pc=arm_thread_state64_get_pc(st);
            if(!dladdr((const void *)pc,&info)||!info.dli_sname||!strstr(info.dli_sname,"mach_msg2_trap"))continue;
            // Native LP64 trap ABI: x3 packs the remote and local names.
            uint32_t remote=(uint32_t)st.__x[3];
            if(!(st.__x[1]&MACH_SEND_MSG))continue;
            mach_port_t comparable=remote;mach_msg_type_name_t disposition=0;
            if(ownedTask) {
                if(mach_port_extract_right(task,remote,MACH_MSG_TYPE_COPY_SEND,&comparable,&disposition)!=KERN_SUCCESS)continue;
            }
            for(unsigned k=0;k<NSERVICES;++k)if(MACH_PORT_VALID(known[k]) && comparable==known[k]) {
                report(@"amsipc subject=%@ blocked_service=%s",subject,services[k]);++matches;
            }
            if(ownedTask && MACH_PORT_VALID(comparable))mach_port_deallocate(mach_task_self(),comparable);
        }
        for(unsigned i=0;i<count;++i)mach_port_deallocate(mach_task_self(),threads[i]);
        vm_deallocate(mach_task_self(),(vm_address_t)threads,count*sizeof(thread_act_t));
    }
    for(unsigned k=0;k<NSERVICES;++k)if(MACH_PORT_VALID(known[k]))mach_port_deallocate(mach_task_self(),known[k]);
    mach_port_deallocate(mach_task_self(),bootstrap);
    if(ownedTask)mach_port_deallocate(mach_task_self(),task);
    report(@"amsipc subject=%@ matched_waiters=%u",subject,matches);
#else
    report(@"amsipc unsupported host architecture");
#endif
}
