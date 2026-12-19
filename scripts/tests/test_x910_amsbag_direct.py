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
static NSString *requestedProfile;
static NSString *countryValue;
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
@interface AMSBagCountryValue : NSObject
- (id)valueWithError:(NSError *__autoreleasing *)error;
@end
@implementation AMSBagCountryValue
- (id)valueWithError:(NSError *__autoreleasing *)error {
 if (error) *error=nil;
 return countryValue ?: @"GBR";
}
@end
@interface AMSBag:NSObject
+ (id)bagForProfile:(id)profile profileVersion:(id)version;
- (id)URLForKey:(id)key;
- (id)stringForKey:(id)key;
@end
@implementation AMSBag
+ (id)bagForProfile:(id)p profileVersion:(id)v {
 assert(([p isEqual:@"Music"] || [p isEqual:@"AppStore"]) && [v isEqual:@"1"]);
 requestedProfile = p;
 return [self new];
}
- (id)URLForKey:(id)key { assert([key isEqual:@"bag-url"] || [key isEqual:@"available-storefronts"]);return badABI ? [AMSWrongValue new] : [AMSBagValue new]; }
- (id)stringForKey:(id)key { assert([key isEqual:@"currentStorefrontCountryCodeISO3A"] || [key isEqual:@"storeFrontId"]);return [AMSBagCountryValue new]; }
@end
@interface TokenProfileBag : AMSBag
@end
@implementation TokenProfileBag
- (id)URLForKey:(id)key {
 assert([key isEqual:@"sign-sap-setup-cert"] || [key isEqual:@"sign-sap-setup"]);
 return [AMSBagValue new];
}
@end
@interface AMSMediaTokenService : NSObject
+ (id)createBagForSubProfile;
@end
@implementation AMSMediaTokenService
+ (id)createBagForSubProfile { return [TokenProfileBag new]; }
@end
@interface AMSMescal : AMSMediaTokenService
@end
@implementation AMSMescal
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
 lines=[NSMutableArray array];amsBagProbeStart(X910BagMusicConfig);pump();amsBagProbeState();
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
 assert([amsInitializerChild() isEqualToString:@"hardware_info_12"]);
 assert([amsInitializerStates() count] < 12);
 assert([[lines componentsJoinedByString:@"\\n"] rangeOfString:@"UNECHOED_VALUE"].location==NSNotFound);
 amsBagProbeStart(X910BagSigningConfig);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"]);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"SECRET_NOT_LOGGED"].location==NSNotFound);
 amsBagProbeStart(X910BagTokenSetup);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"] && !gAMSBagProbe[@"reference"]);
 amsBagProbeStart(X910BagMescalCertificate);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"]);
 amsBagProbeStart(X910BagMescalSetup);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"]);
 amsBagProbeStart(X910BagAppStoreRegion);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"phase"] isEqual:@"finished_value"]);
 assert([lines containsObject:@"appstore_bag_region available=1 matches_es=0"]);
 countryValue=@"143454";
 amsBagProbeStart(X910BagAppStoreIdentifier);pump();amsBagProbeState();
 assert([requestedProfile isEqual:@"AppStore"] && [lines.lastObject isEqual:@"amsbag store_region=es"]);
 countryValue=@"143441";
 amsBagProbeStart(X910BagMusicIdentifier);pump();amsBagProbeState();
 assert([requestedProfile isEqual:@"Music"] && [lines.lastObject isEqual:@"amsbag store_region=us"]);
 countryValue=@"SECRET_NOT_LOGGED";
 amsBagProbeStart(X910BagMusicIdentifier);pump();amsBagProbeState();
 assert([lines.lastObject isEqual:@"amsbag store_region=other"]);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"143454"].location==NSNotFound);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"143441"].location==NSNotFound);
 amsBagProbeStart(X910BagAppStoreDirectory);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"value"] boolValue] && !gAMSBagProbe[@"region"]);
 amsBagProbeStart(X910BagMusicDirectory);pump();amsBagProbeState();
 assert([gAMSBagProbe[@"value"] boolValue] && !gAMSBagProbe[@"region"]);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"SECRET_NOT_LOGGED"].location==NSNotFound);
 assert([[lines componentsJoinedByString:@"\n"] rangeOfString:@"GBR"].location==NSNotFound);
 badABI=YES;
 amsBagProbeStart(X910BagMusicConfig);pump();assert([gAMSBagProbe[@"phase"] isEqual:@"reader_abi_unavailable"]);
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
