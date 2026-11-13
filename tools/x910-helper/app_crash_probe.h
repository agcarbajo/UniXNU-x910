/* Read existing OS crash metadata for two fixed test apps. No raw reports. */
static void appCrashBrief(NSString *app) {
    if(![app isEqualToString:@"Music"] && ![app isEqualToString:@"AppStore"])return;
    NSFileManager *fm=[NSFileManager defaultManager];NSMutableArray *files=[NSMutableArray array];
    for(NSString *root in @[@"/private/var/mobile/Library/Logs/CrashReporter",@"/private/var/mobile/Library/Logs/CrashReporter/Retired",@"/private/var/root/Library/Logs/CrashReporter"]) {
        for(NSString *name in [fm contentsOfDirectoryAtPath:root error:nil]) {
            if(![name hasPrefix:[app stringByAppendingString:@"-"]] || ![name containsString:@".ips"])continue;
            NSString *path=[root stringByAppendingPathComponent:name];NSDictionary *attrs=[fm attributesOfItemAtPath:path error:nil];
            if([attrs[NSFileSize] unsignedLongLongValue]>4*1024*1024)continue;
            [files addObject:@{@"path":path,@"time":attrs[NSFileModificationDate]?:[NSDate distantPast]}];
        }
    }
    [files sortUsingComparator:^NSComparisonResult(NSDictionary *a,NSDictionary *b){return[b[@"time"] compare:a[@"time"]];}];
    report(@"appcrash app=%@ available_reports=%lu",app,(unsigned long)files.count);
    for(NSUInteger i=0;i<MIN((NSUInteger)3,files.count);++i) {
        NSData *raw=[NSData dataWithContentsOfFile:files[i][@"path"]];
        if(!raw.length){report(@"appcrash rank=%lu unreadable",(unsigned long)i);continue;}
        id obj=[NSJSONSerialization JSONObjectWithData:raw options:0 error:nil];
        if(!obj) {
            const uint8_t *p=raw.bytes;NSUInteger at=0;while(at<raw.length&&p[at]!='\n')++at;
            if(at<raw.length)obj=[NSJSONSerialization JSONObjectWithData:[raw subdataWithRange:NSMakeRange(at+1,raw.length-at-1)] options:0 error:nil];
        }
        if(![obj isKindOfClass:[NSDictionary class]]){report(@"appcrash rank=%lu unparsed",(unsigned long)i);continue;}
        NSDictionary *term=[obj[@"termination"] isKindOfClass:[NSDictionary class]]?obj[@"termination"]:@{};
        NSDictionary *exception=[obj[@"exception"] isKindOfClass:[NSDictionary class]]?obj[@"exception"]:@{};
        NSString *ns=term[@"namespace"];
        if(![@[@"FRONTBOARD",@"RUNNINGBOARD",@"SPRINGBOARD",@"DYLD",@"CODESIGNING",@"SIGNAL",@"RESOURCE",@"JETSAM",@"WATCHDOG"] containsObject:ns])ns=@"other";
        NSString *type=exception[@"type"];
        if(![type isKindOfClass:[NSString class]]||![type hasPrefix:@"EXC_"]||type.length>40)type=@"other";
        unsigned long long code=[term[@"code"] respondsToSelector:@selector(unsignedLongLongValue)]?[term[@"code"] unsignedLongLongValue]:0;
        report(@"appcrash app=%@ rank=%lu type=%@ namespace=%@ code=%llu",app,(unsigned long)i,type,ns,code);
        NSArray *threads=[obj[@"threads"] isKindOfClass:[NSArray class]]?obj[@"threads"]:@[];
        NSArray *images=[obj[@"usedImages"] isKindOfClass:[NSArray class]]?obj[@"usedImages"]:@[];
        NSUInteger fault=[obj[@"faultingThread"] respondsToSelector:@selector(unsignedIntegerValue)]?[obj[@"faultingThread"] unsignedIntegerValue]:NSNotFound;
        if(fault>=threads.count)continue;
        NSArray *frames=threads[fault][@"frames"];
        for(NSUInteger f=0;f<MIN((NSUInteger)10,frames.count);++f) {
            NSDictionary *frame=frames[f];NSUInteger index=[frame[@"imageIndex"] unsignedIntegerValue];
            NSString *module=index<images.count?images[index][@"name"]:@"unknown";
            if(![module isKindOfClass:[NSString class]]||module.length>100)module=@"unknown";
            NSNumber *offset=frame[@"imageOffset"];
            report(@"appcrash frame=%lu module=%@ offset=%llu",(unsigned long)f,module,offset.unsignedLongLongValue);
        }
    }
}
