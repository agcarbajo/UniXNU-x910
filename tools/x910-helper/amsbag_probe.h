/* Original AMS framework, public configuration lookup only. No values logged. */
#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>

static NSMutableDictionary *gAMSBagProbe;
static int gAMSBagProbeActive;
static uint64_t gAMSBagProbeStart;
static id gAMSBagObject;
static id gAMSBagValueObject;
static NSMutableDictionary *gAMSUAProbe;
static int gAMSUAActive;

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
static void amsBagProbeStartWithSigningConfig(BOOL signingConfig) {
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
                if (signingConfig) {
                    Class tokenService=NSClassFromString(@"AMSMediaTokenService");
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
                    if (version[0]=='@') bag=((id(*)(id,SEL,id,id))objc_msgSend)(cls,factory,@"Music",@"1");
                    else if (version[0]=='Q') bag=((id(*)(id,SEL,id,uint64_t))objc_msgSend)(cls,factory,@"Music",1);
                    else { amsProbePhase(@"unsupported_version_abi"); goto finish; }
                } else if (amsProbeObjectMethod(cls,NSSelectorFromString(@"bag"),2)) {
                    bag=((id(*)(id,SEL))objc_msgSend)(cls,NSSelectorFromString(@"bag"));
                } else { amsProbePhase(@"factory_unavailable"); goto finish; }
                if (!bag) { amsProbePhase(@"factory_nil"); goto finish; }
                @synchronized(gAMSBagProbe) { gAMSBagObject=bag; }
                amsProbePhase(@"original_bag_ready");
                SEL lookup=NSSelectorFromString(@"URLForKey:");
                if (!amsProbeObjectMethod(bag,lookup,3) || amsProbeType([[bag methodSignatureForSelector:lookup] getArgumentTypeAtIndex:2])[0]!='@') {
                    amsProbePhase(@"lookup_abi_unavailable"); goto finish;
                }
                // Reads one public configuration value. Its URL is never printed or opened.
                NSString *key=signingConfig?@"sign-sap-setup-cert":@"bag-url";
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
                }
                amsProbePhase(error?@"finished_error":value?@"finished_value":@"finished_nil");
            } @catch(NSException *exception) { amsProbePhase(@"objc_exception"); }
            }
finish:
            __atomic_store_n(&gAMSBagProbeActive,0,__ATOMIC_RELEASE);
        });
    });
    if (signingConfig) report(@"amsbag started profile=native_media_token key=signing_certificate_url");
    else report(@"amsbag started profile=Music version=1 key=public_config");
}
static void amsBagProbeStart(void) { amsBagProbeStartWithSigningConfig(NO); }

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
static void amsMescalInitStart(void) {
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
                BOOL armed=sysctlbyname(scope,NULL,NULL,&flag,sizeof(flag))==0;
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
