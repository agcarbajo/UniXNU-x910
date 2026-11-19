from pathlib import Path
import os,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2]
class AMSBagDirectTests(unittest.TestCase):
 def test_guarded_original_api_adapter_and_main_callbacks(self):
  code=r'''
#import <Foundation/Foundation.h>
#include <dlfcn.h>
#include <dispatch/dispatch.h>
#include <assert.h>
static NSMutableArray *lines;
static BOOL badABI;
@interface AMSWrongValue:NSObject
- (int)valueWithError:(NSError **)error;
@end
@implementation AMSWrongValue
- (int)valueWithError:(NSError **)error { abort(); }
@end
static void report(NSString *fmt,...) { va_list args;va_start(args,fmt);NSString *s=[[NSString alloc]initWithFormat:fmt arguments:args];va_end(args);[lines addObject:s]; }
@interface AMSUserAgent:NSObject
- (id)_sharedComponentFairPlayDeviceType;
@end
@implementation AMSUserAgent
- (id)_sharedComponentFairPlayDeviceType { return @"PRIVATE_COMPONENT_DO_NOT_LOG"; }
@end
@interface AMSBagValue:NSObject
- (id)valueWithError:(NSError *__autoreleasing *)error;
@end
@implementation AMSBagValue
- (id)valueWithError:(NSError *__autoreleasing *)error {
 dispatch_sync(dispatch_get_main_queue(), ^{});
 if(error)*error=nil;
 return [NSURL URLWithString:@"https://example.invalid/SECRET_NOT_LOGGED"];
}
@end
@interface AMSBag:NSObject
+ (id)bagForProfile:(id)profile profileVersion:(id)version;
- (id)URLForKey:(id)key;
@end
@implementation AMSBag
+ (id)bagForProfile:(id)p profileVersion:(id)v { assert([p isEqual:@"Music"] && [v isEqual:@"1"]);return [self new]; }
- (id)URLForKey:(id)key { assert([key isEqual:@"bag-url"]);return badABI ? [AMSWrongValue new] : [AMSBagValue new]; }
@end
@interface TokenProfileBag : AMSBag
@end
@implementation TokenProfileBag
- (id)URLForKey:(id)key {
 assert([key isEqual:@"sign-sap-setup-cert"]);
 return [AMSBagValue new];
}
@end
@interface AMSMediaTokenService : NSObject
+ (id)createBagForSubProfile;
@end
@implementation AMSMediaTokenService
+ (id)createBagForSubProfile { return [TokenProfileBag new]; }
@end
@interface AMSMescalFairPlay : NSObject
- (instancetype)initWithMescalType:(NSUInteger)type logKey:(NSString *)key error:(NSError **)error;
@end
@implementation AMSMescalFairPlay
- (instancetype)initWithMescalType:(NSUInteger)type logKey:(NSString *)key error:(NSError **)error {
 assert(type==0);
 if (error) *error=[NSError errorWithDomain:@"AMSErrorDomain" code:12
  userInfo:@{@"AMSFailureReason":@"Failed to fetch hardware info. UNECHOED_VALUE"}];
 return nil;
}
@end
#include "HEADER"
static int badReader(id self,SEL sel,NSError **error) { abort(); }
static void pump(void) {
 NSDate *limit=[NSDate dateWithTimeIntervalSinceNow:5];
 while(__atomic_load_n(&gAMSBagProbeActive,__ATOMIC_ACQUIRE) && limit.timeIntervalSinceNow>0)
  CFRunLoopRunInMode(kCFRunLoopDefaultMode,0.01,true);
 assert(gAMSBagProbeActive==0);
}
int main(void) { @autoreleasepool {
 lines=[NSMutableArray array];amsBagProbeStart();pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"]);
 assert([gAMSBagProbe[@"value"] boolValue]);
 amsUAProbeStart();
 NSDate *uaLimit=[NSDate dateWithTimeIntervalSinceNow:3];
 while(gAMSUAActive && uaLimit.timeIntervalSinceNow>0)CFRunLoopRunInMode(kCFRunLoopDefaultMode,0.01,true);
 assert(gAMSUAActive==0 && [gAMSUAProbe[@"present"] boolValue]);amsUAProbeState();
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"PRIVATE_COMPONENT_DO_NOT_LOG"].location==NSNotFound);

 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"SECRET_NOT_LOGGED"].location==NSNotFound);
 amsMescalInitStart();
 NSDate *mescalLimit=[NSDate dateWithTimeIntervalSinceNow:3];
 while (__atomic_load_n(&gAMSMescalInitActive,__ATOMIC_ACQUIRE) && mescalLimit.timeIntervalSinceNow>0)
   CFRunLoopRunInMode(kCFRunLoopDefaultMode,0.01,true);
 amsMescalInitState();
 assert([lines.lastObject containsString:@"failed stage=hardware_info domain=AMSErrorDomain code=12"]);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"UNECHOED_VALUE"].location==NSNotFound);
 amsBagProbeStartWithSigningConfig(YES);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"]);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"SECRET_NOT_LOGGED"].location==NSNotFound);
 badABI=YES;
 amsBagProbeStart();pump();assert([gAMSBagProbe[@"phase"] isEqual:@"reader_abi_unavailable"]);
 } return 0; }
'''.replace('HEADER',str(ROOT/'tools/x910-helper/amsbag_probe.h'))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.m').write_text(code)
   env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
   r=subprocess.run(['/usr/bin/xcrun','-sdk','macosx','clang','-fobjc-arc','-fblocks','-framework','Foundation',str(p/'test.m'),'-o',str(p/'test')],env=env,capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr)
   r=subprocess.run([str(p/'test')],capture_output=True,text=True,timeout=10)
   self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__':unittest.main()
