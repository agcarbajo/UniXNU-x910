from pathlib import Path
import os,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2]
class SafeErrorMetadataTests(unittest.TestCase):
 def test_only_fixed_stages_and_integer_status_escape(self):
  source=r'''
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <assert.h>
#include "HEADER"
#include "CATALOG_HEADER"
int main(void) { @autoreleasepool {
 NSString *secret=@"PRIVATE@example.invalid PRIVATE_TOKEN_9";
 assert([catalogStorefrontMarker([[NSString stringWithFormat:@"AMSBagActiveAccountProvider %@ The local account doesn't have a storefront",secret] lowercaseString]) isEqualToString:@"local_storefront_absent"]);
 assert([catalogStorefrontMarker(@"local account does not have a storefront") isEqualToString:@"local_storefront_absent"]);
 assert([catalogStorefrontMarker(@"storefront is nil") isEqualToString:@"storefront_absent"]);
 assert(!catalogStorefrontMarker(@"the local account has a storefront"));
 NSString *text=[NSString stringWithFormat:@"AMSFairPlayGetHardwareInfo: [%@] Failed to fetch hardware info. Error = -123",secret];
 NSArray *a=x910AMSFailureMetadata(text);
 assert([a containsObject:@"amsfailure stage=hardware_info status=-123"]);
 assert([a containsObject:@"amsfailure stage=hardware_info_missing"]);
 assert([[a componentsJoinedByString:@" "] rangeOfString:@"PRIVATE"].location==NSNotFound);
 a=x910AMSFailureMetadata([NSString stringWithFormat:@"SAPInit failed: -42000 %@",secret]);
 assert([a containsObject:@"amsfailure stage=sap_init status=-42000"]);
 assert([[a componentsJoinedByString:@" "] rangeOfString:secret].location==NSNotFound);
 a=x910AMSFailureMetadata([NSString stringWithFormat:@"Could not SAP prime: 42005 %@",secret]);
 assert([a containsObject:@"amsfailure stage=sap_prime_failed"]);
 assert([a containsObject:@"amsfailure stage=sap_prime status=42005"]);
 assert([[a componentsJoinedByString:@" "] rangeOfString:secret].location==NSNotFound);
 assert(x910AMSFailureMetadata(secret).count==0);
 assert(x910AMSFailureMetadata(@"Account password and token").count==0);
 assert(x910AMSFailureMetadata(@"SAPInit failed: nonnumeric").count==0);
 assert(x910AMSFailureMetadata(@"SAPInit failed: 12345678901234").count==0);
 NSData *bag = [NSPropertyListSerialization dataWithPropertyList:@{
     @"urls": @[@{@"token": @"https://sf-api-token-service.itunes.apple.com/apiToken?other=PUBLIC"}]
 } format:NSPropertyListXMLFormat_v1_0 options:0 error:NULL];
 assert(catalogLoadPublicBag(catalogPublicBagDictionary(bag)) == 1);
 NSString *wrapped = @"<Document xmlns=\"http://www.apple.com/itms/\"><Protocol>"
     "<plist version=\"1.0\"><dict><key>token</key>"
     "<string>https://sf-api-token-service.itunes.apple.com/apiToken</string>"
     "</dict></plist></Protocol></Document>";
 assert(catalogLoadPublicBag(catalogPublicBagDictionary([wrapped dataUsingEncoding:NSUTF8StringEncoding])) == 1);
 assert([catalogPublicRegion(@{@"currentStorefrontCountryCodeISO3A":@"USA"},@"143454-2,8")
     isEqualToString:@"public_header=es public_body=us"]);
 assert([catalogPublicRegion(@{@"currentStorefrontCountryCodeISO3A":secret},nil)
     isEqualToString:@"public_header=unavailable public_body=unavailable"]);
 struct x910_catalog_status result = x910AMSCatalogStatus(
     @"AMSURL = \"https://sf-api-token-service.itunes.apple.com/apiToken?secret=PRIVATE\"; AMSStatusCode = 500");
 assert(result.status == 500 && [result.service isEqualToString:@"itunes"]);
 assert([result.route isEqualToString:@"media_token"]);
 assert([result.origin isEqualToString:@"token"] && result.endpoint > 0);
 assert(result.publishedOrigin && result.publishedPath);
 NSUInteger tokenEndpoint = result.endpoint;
 NSUInteger peer = result.peer;
 assert(peer && !result.punctuationCandidate);
 NSString *ref = catalogConfigurationReference([NSURL URLWithString:@"https://sf-api-token-service.itunes.apple.com/apiToken?secret=PRIVATE"]);
 assert(([ref isEqualToString:[NSString stringWithFormat:@"peer=%lu endpoint=%lu", peer, tokenEndpoint]]));
 assert(!catalogConfigurationReference(@"PRIVATE"));
 assert(!catalogConfigurationReference([NSURL URLWithString:@"http://one.itunes.apple.com/url"]));
 assert(!catalogConfigurationReference([NSURL URLWithString:@"https://one.itunes.apple.com.invalid/url"]));
 assert(!catalogConfigurationReference([NSURL URLWithString:@"https://user@one.itunes.apple.com/url"]));
 for (NSString *suffix in @[@",", @"}", @"]", @")", @"},"]) {
     NSString *url = [@"https://sf-api-token-service.itunes.apple.com/apiToken" stringByAppendingString:suffix];
     result = x910AMSCatalogStatus([NSString stringWithFormat:@"AMSURL=%@ AMSStatusCode=500",url]);
     assert(result.peer == peer && result.endpoint != tokenEndpoint && result.punctuationCandidate == tokenEndpoint);
     result = x910AMSCatalogStatus([NSString stringWithFormat:@"AMSURL=\"%@\"; AMSStatusCode=500",url]);
     assert(!result.punctuationCandidate && result.endpoint != tokenEndpoint);
     result = x910AMSCatalogStatus([NSString stringWithFormat:@"AMSURL=%@?item=PRIVATE AMSStatusCode=500",url]);
     assert(!result.punctuationCandidate && result.endpoint != tokenEndpoint);
 }
 result = x910AMSCatalogStatus(@"AMSStatusCode=500 AMSURL=https://other.itunes.apple.com/apiToken");
 assert(result.peer && result.peer != peer && result.endpoint != tokenEndpoint);
 result = x910AMSCatalogStatus(@"AMSStatusCode=500 AMSURL=https://sf-api-token-service.itunes.apple.com/apiToken?other=PRIVATE");
 assert(result.endpoint == tokenEndpoint);
 result = x910AMSCatalogStatus(@"AMSStatusCode=500 AMSURL=https://sf-api-token-service.itunes.apple.com/other");
 assert(result.publishedOrigin && !result.publishedPath);
 result = x910AMSCatalogStatus(@"AMSStatusCode=403 AMSURL=https://client-api.itunes.apple.com/WebObjects/MZStorePlatform.woa/wa/lookup");
 assert(result.status == 403 && [result.route isEqualToString:@"catalog"]);
 assert([result.origin isEqualToString:@"lookup"] && result.endpoint != tokenEndpoint);
 assert(!result.publishedOrigin && !result.publishedPath);
 result = x910AMSCatalogStatus(@"AMSURL=https://itunes.apple.com/WebObjects/MZStore.woa/wa/availableStoreFronts; AMSStatusCode:404");
 assert(result.status == 404 && [result.route isEqualToString:@"storefront"]);
 result = x910AMSCatalogStatus(
     @"AMSURL=<private>; AMSStatusCode=500 underlying AMSURL=https://sf-api-token-service.itunes.apple.com/apiToken");
 assert(result.status == 500 && [result.service isEqualToString:@"unavailable"]);
 assert([result.route isEqualToString:@"unavailable"]);
 assert(result.endpoint == 0);
 assert(x910AMSCatalogStatus(@"AMSStatusCode=500 AMSStatusCode=403").status == 0);
 NSString *task = catalogTransportTaskKey(@"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> received response, status 200 PRIVATE");
 assert([task isEqualToString:catalogTransportTaskKey(@"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> finished successfully")]);
 assert(![task isEqualToString:catalogTransportTaskKey(@"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<5> finished successfully")]);
 assert([task rangeOfString:@"PRIVATE"].location == NSNotFound);
 NSString *challenge = @"AppSSO will manage Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> url https://amp-api.music.apple.com/private?q=SECRET code 401 token SECRET flag 0";
 assert([task isEqualToString:catalogTransportTaskKey(challenge)]);
 assert([catalogTransportChallenge(challenge) isEqualToString:@"sso_manage status=401 service=music"]);
 NSString *request = @"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> Current Request URL: https://amp-api.music.apple.com/v1/catalog/es/private?q=SECRET";
 assert([task isEqualToString:catalogTransportTaskKey(request)]);
 assert([catalogTransportChallenge(request) isEqualToString:@"request_url service=music route=catalog"]);
 assert([catalogTransportChallenge(@"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> Current Request URL: <private>") isEqualToString:@"request_url_unavailable"]);
 NSArray *connection = @[@"3", @"api.music.apple.com"];
 assert([catalogConnectionStart(@"nw_connection_start [C3 00112233-4455-6677-8899-AABBCCDDEEFF api.music.apple.com:443 tcp] start")
     isEqualToArray:connection]);
 assert(!catalogConnectionStart(@"nw_connection_start [C3 00112233-4455-6677-8899-AABBCCDDEEFF <private>:443 tcp] start"));
 assert([catalogTransportChallenge(@"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> finished with error [-999] PRIVATE") isEqualToString:@"finished_with_error code=-999"]);
 assert([catalogTransportChallenge(@"Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> does not have a valid challenge so canceling") isEqualToString:@"challenge_invalid"]);
 } return 0; }
'''.replace('CATALOG_HEADER',str(ROOT/'tools/x910-helper/ams_catalog_metadata.h')).replace(
    'HEADER',str(ROOT/'tools/x910-helper/ams_error_metadata.h'))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.m').write_text(source);env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
   r=subprocess.run(['/usr/bin/xcrun','-sdk','macosx','clang','-fobjc-arc','-fblocks','-framework','Foundation',str(p/'test.m'),'-o',str(p/'test')],env=env,capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr)
   r=subprocess.run([str(p/'test')],capture_output=True,text=True,timeout=10);self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__':unittest.main()
