from pathlib import Path
import os,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2]
class SoftwareUIDTests(unittest.TestCase):
 def test_actual_uid_derivation_and_source_isolation_with_public_nist_vectors(self):
  code=r'''
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <CommonCrypto/CommonCryptor.h>
using IOReturn=int;static const int kIOReturnSuccess=0,kIOReturnNotReady=-1,kIOReturnError=-2;
struct IOAESKeyData {unsigned bits;unsigned char bytes[32];unsigned selector;};
struct aes_encrypt_ctx {unsigned char key[32];unsigned length;};
static int aes_encrypt_key(const unsigned char*k,int len,aes_encrypt_ctx*c){memcpy(c->key,k,len);c->length=len;return 0;}
static int aes_encrypt_cbc(const unsigned char*i,const unsigned char*iv,unsigned n,unsigned char*o,aes_encrypt_ctx*c){size_t size=0;return CCCrypt(kCCEncrypt,kCCAlgorithmAES,0,c->key,c->length,iv,i,n*16,o,n*16,&size);}
static void cc_clear(size_t n,void*p){volatile unsigned char*v=(volatile unsigned char*)p;while(n--)*v++=0;}
static int enabled,loads,error_code;
static int PE_parse_boot_argn(const char*name,int*out,size_t n){assert(!strcmp(name,"-xu") && n==sizeof(int));*out=enabled;return enabled;}
extern "C" volatile unsigned x910_local_uid_file_created=0,x910_local_uid_file_loaded=0;
extern "C" volatile int x910_local_uid_file_error=0;
static const unsigned char publicRoot[32]={0x60,0x3d,0xeb,0x10,0x15,0xca,0x71,0xbe,0x2b,0x73,0xae,0xf0,0x85,0x7d,0x77,0x81,0x1f,0x35,0x2c,0x07,0x3b,0x61,0x08,0xd7,0x2d,0x98,0x10,0xa3,0x09,0x14,0xdf,0xf4};
extern "C" const unsigned char x910_uid2201_public_context[16]={0x6b,0xc1,0xbe,0xe2,0x2e,0x40,0x9f,0x96,0xe9,0x3d,0x7e,0x11,0x73,0x93,0x17,0x2a};
extern "C" const unsigned char x910_uid2204_public_context[16]={0xae,0x2d,0x8a,0x57,0x1e,0x03,0xac,0x9c,0x9e,0xb7,0x6f,0xac,0x45,0xaf,0x8e,0x51};
extern "C" int x910_local_uid_read_or_create(unsigned char out[32]){loads++;if(error_code)return error_code;memcpy(out,publicRoot,32);return 0;}
#include "HEADER"
int main(){
 IOAESKeyData input={128,{1,2,3},0},effective={};
 assert(x910_prepare_software_uid()==0 && loads==0 && !x910_software_uid_ready);
 assert(x910_software_source_supported(0) && !x910_software_source_supported(2000) && !x910_software_source_supported(2201));
 assert(!x910_software_source_supported(2204));
 assert(x910_resolve_software_key(input,effective) && effective.bits==128 && effective.bytes[0]==1);
 enabled=1;error_code=7;assert(x910_prepare_software_uid()==kIOReturnNotReady && !x910_software_uid_ready);
 error_code=0;assert(x910_prepare_software_uid()==0 && x910_software_uid_ready);
 int before=loads;assert(x910_prepare_software_uid()==0 && loads==before);
 assert(x910_software_source_supported(2000) && x910_software_source_supported(2201));
 assert(!x910_software_source_supported(2001) && !x910_software_source_supported(1000));
 input.selector=2000;assert(x910_resolve_software_key(input,effective) && effective.bits==256 && !memcmp(effective.bytes,publicRoot,32));
 input.selector=2201;assert(x910_resolve_software_key(input,effective) && effective.bits==128);
 // NIST SP800-38A F.1.5 AES-256 ECB equals single CBC block with zero IV.
 const unsigned char expected[16]={0xf3,0xee,0xd1,0xbd,0xb5,0xd2,0xa0,0x3c,0x06,0x4b,0x5a,0x7e,0x3d,0xb1,0x81,0xf8};
 assert(!memcmp(effective.bytes,expected,16) && effective.selector==0);
 input.selector=0x80000000U|2201;assert(x910_resolve_software_key(input,effective) && !memcmp(effective.bytes,expected,16));
 const unsigned char expected2204[16]={0x59,0x1c,0xcb,0x10,0xd4,0x10,0xed,0x26,0xdc,0x5b,0xa7,0x4a,0x31,0x36,0x28,0x70};
 input.selector=2204;
 assert(x910_software_source_supported(2204) && x910_resolve_software_key(input,effective) && effective.bits==128);
 assert(!memcmp(effective.bytes,expected2204,16) && effective.selector==0);
 assert(!x910_software_source_supported(2209));
 input.selector=2001;assert(!x910_resolve_software_key(input,effective));
 assert(input.bits==128 && input.selector==2001 && input.bytes[0]==1);
}
'''.replace('HEADER',str(ROOT/'diagnostics/software-aes27/SoftwareUID.h'))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'pexpert').mkdir();(p/'pexpert/pexpert.h').write_text('');(p/'check.cpp').write_text(code)
   env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
   r=subprocess.run(['xcrun','-sdk','macosx','clang++','-O2','-std=c++17','-fsanitize=address,undefined','-I',str(p),str(p/'check.cpp'),'-o',str(p/'check')],env=env,capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr);r=subprocess.run([str(p/'check')],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__':unittest.main()
