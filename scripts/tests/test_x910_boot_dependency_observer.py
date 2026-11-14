from pathlib import Path
import shutil,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_prepare_boot_dependency_observer import service,clock
class BootDependencyTests(unittest.TestCase):
 def compile_run(self,code,cpp=False):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);src=p/('test.cpp' if cpp else 'test.c');src.write_text(code)
   r=subprocess.run([shutil.which('clang++' if cpp else 'clang'),'-O2','-fsanitize=address,undefined',str(src),'-o',str(p/'test')],capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr);r=subprocess.run([str(p/'test')],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
 def test_matching_consumption_and_return_preserved(self):
  original='''
IOService *
IOService::waitForService( OSDictionary * matching,
 mach_timespec_t *timeout )
{
 IOService *result=waitForMatchingService(matching,timeout?timeout->n:0);
 matching->release();
 if(result) result->release();
\treturn result;
}
'''
  code='''#include <stdint.h>
#include <cstring>
#include <cassert>
static int dictionary_releases,result_releases,calls,events,watch=1;static bool available=true;
struct OSString {const char *s;bool isEqualTo(const char *v){return !strcmp(s,v);} };
struct OSDictionary {OSString *value;void *getObject(const char*){return value;}void release(){dictionary_releases++;}};
struct mach_timespec_t {unsigned n;};const char *gIOProviderClassKey="IOProviderClass";
#define OSDynamicCast(T,v) static_cast<T*>(v)
struct IOService {static IOService *waitForService(OSDictionary*,mach_timespec_t*);static IOService *waitForMatchingService(OSDictionary*,unsigned long);void release(){result_releases++;}} result;
IOService *IOService::waitForMatchingService(OSDictionary*,unsigned long){calls++;return available?&result:nullptr;}
extern "C" int x910_boot_caller(uintptr_t){return watch;}
extern "C" void x910_boot_io_event(uintptr_t,unsigned,unsigned){events++;}
'''+service(original)+'''
int main(){OSString aes={"IOAESAccelerator"};OSDictionary m={&aes};
 assert(IOService::waitForService(&m,nullptr)==&result && calls==1 && dictionary_releases==1 && result_releases==1 && events==2);
 available=false;assert(IOService::waitForService(&m,nullptr)==nullptr && calls==2 && dictionary_releases==2 && result_releases==1 && events==4);
 watch=0;assert(IOService::waitForService(&m,nullptr)==nullptr && events==4 && dictionary_releases==3);
}
''';self.compile_run(code,True)
 def test_calendar_outputs_unchanged(self):
  original='''
void
clock_get_calendar_microtime(uint64_t *secs, unsigned *microsecs)
{
\tclock_get_calendar_absolute_and_microtime(secs, microsecs, NULL);
}
'''
  code='''#include <stdint.h>
#include <stddef.h>
#include <assert.h>
static uint64_t seed;static unsigned calls,events;
void clock_get_calendar_absolute_and_microtime(uint64_t*s,unsigned*u,void*p){(void)p;calls++;if(s)*s=seed;if(u)*u=123;}
void x910_boot_clock(uintptr_t c,uint64_t s){(void)c;events++;assert(s==seed);}
'''+clock(original)+'''
int main(void){uint64_t s;unsigned u;seed=0;clock_get_calendar_microtime(&s,&u);assert(s==0 && u==123 && calls==1 && events==1);seed=1794600000;clock_get_calendar_microtime(&s,&u);assert(s==seed && u==123 && calls==2 && events==2);clock_get_calendar_microtime(NULL,&u);assert(u==123 && calls==3 && events==2);}
''';self.compile_run(code)
 def test_unknown_sources_rejected(self):
  for fn in (service,clock):
   with self.assertRaises(ValueError):fn('unexpected')
if __name__=='__main__':unittest.main()
