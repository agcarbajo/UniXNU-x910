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
int main(void) { @autoreleasepool {
 NSString *secret=@"PRIVATE@example.invalid PRIVATE_TOKEN_9";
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
 } return 0; }
'''.replace('HEADER',str(ROOT/'tools/x910-helper/ams_error_metadata.h'))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.m').write_text(source);env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
   r=subprocess.run(['/usr/bin/xcrun','-sdk','macosx','clang','-fobjc-arc','-fblocks','-framework','Foundation',str(p/'test.m'),'-o',str(p/'test')],env=env,capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr)
   r=subprocess.run([str(p/'test')],capture_output=True,text=True,timeout=10);self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__':unittest.main()
