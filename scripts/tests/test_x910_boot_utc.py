from pathlib import Path
import shutil,struct,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_boot_utc_adt import candidate,refresh
from x910_product_profile_candidate import parse_dt
from test_x910_product_profile_candidate import node
ROOT=Path(__file__).resolve().parents[2]
class BootUTCTests(unittest.TestCase):
 def test_refresh_requires_exact_template_and_changes_only_utc(self):
  old=1794621088
  # The same bytes elsewhere in the tree are unrelated to the UTC property.
  template=node('root',[('serial-number',b'X910-LOCAL\0'),('mlb-serial-number',b'X910-LOCAL\0')],
                [node('chosen',[('other',struct.pack('<Q',old))]),node('product',[])])
  previous=candidate(template,old)
  self.assertEqual(refresh(template,previous,old+1),candidate(template,old+1))
  for invalid in [template,previous.replace(b'other',b'OTHER'),previous.replace(b'X910-LOCAL',b'NOT-LOCAL!'),
                  previous.replace(b'unixnu-utc-seconds',b'unixnu-utc-invalid'),previous[:-8]]:
   with self.assertRaises(ValueError):refresh(template,invalid,old+1)
  with self.assertRaises(ValueError):refresh(template,previous,0)
 def test_real_utc_property_only(self):
  raw=node('root',[('serial-number',b'X910-LOCAL\0'),('mlb-serial-number',b'X910-LOCAL\0')],[node('chosen',[('other',b'unchanged')]),node('product',[])])
  out=candidate(raw,1794621088);a=parse_dt(raw);b=parse_dt(out)
  self.assertEqual(b['/chosen']['properties'].pop('unixnu-utc-seconds')['value'],struct.pack('<Q',1794621088))
  for path in a:self.assertEqual(a[path]['properties'],b[path]['properties'])
  self.assertEqual(len(out)-len(raw),44)
  with self.assertRaises(ValueError):candidate(out,1794621088)
  for invalid in [0,1577836799,4102444800]:
   with self.assertRaises(ValueError):candidate(raw,invalid)
  with self.assertRaises(ValueError):candidate(raw.replace(b'X910-LOCAL',b'NOT-LOCAL!'),1794621088)
 def test_fallback_preserves_valid_clock_and_rejects_bad_seed(self):
  code=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
typedef uint64_t clock_sec_t;typedef unsigned clock_usec_t;typedef void *DTEntry;
#define kSuccess 1
static uint64_t seed,uptime;static unsigned uptime_us;static int present=1;static unsigned length=8,reads;
static void clock_get_system_microtime(clock_sec_t*s,clock_usec_t*u){*s=uptime;*u=uptime_us;}
static int SecureDTLookupEntry(void*p,const char*s,DTEntry*e){(void)p;assert(!strcmp(s,"/chosen"));*e=(void*)1;return present?1:-1;}
static int SecureDTGetProperty(DTEntry e,const char*s,const void**p,unsigned*n){(void)e;assert(!strcmp(s,"unixnu-utc-seconds"));reads++;*p=&seed;*n=length;return 1;}
#include "HEADER"
int main(void){
 clock_sec_t secs=1794621088;clock_usec_t us=123;seed=1794621080;
 x910_boot_utc_fallback(&secs,&us);assert(secs==1794621088 && us==123 && reads==0);
 secs=0;present=0;x910_boot_utc_fallback(&secs,&us);assert(secs==0 && us==123);
 present=1;length=4;x910_boot_utc_fallback(&secs,&us);assert(secs==0 && us==123);
 length=8;seed=0;x910_boot_utc_fallback(&secs,&us);assert(secs==0 && us==123);
 seed=4102444800ULL;x910_boot_utc_fallback(&secs,&us);assert(secs==0 && us==123);
 seed=1794621088;uptime=2;uptime_us=456;
 secs=0;us=0;x910_boot_utc_early(false,&secs,&us);assert(secs==seed+2 && us==456 && x910_utc_seed_used==0);
 uptime=30;secs=0;us=0;x910_boot_utc_early(false,&secs,&us);assert(secs==seed+30 && us==456);
 secs=22;us=33;x910_boot_utc_early(true,&secs,&us);assert(secs==22 && us==33);
 secs=1794629999;us=9;x910_boot_utc_early(false,&secs,&us);assert(secs==1794629999 && us==9);
 uptime=604801;secs=0;us=123;x910_boot_utc_early(false,&secs,&us);assert(secs==0 && us==123);
 uptime=30;secs=0;x910_boot_utc_fallback(&secs,&us);assert(secs==seed+30 && us==456);
 secs=0;us=9;seed++;x910_boot_utc_fallback(&secs,&us);assert(secs==0 && us==9);
}
'''.replace('HEADER',str(ROOT/'diagnostics/iokit-observer/boot_utc.h'))
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'pexpert').mkdir();(p/'pexpert/device_tree.h').write_text('');(p/'test.c').write_text(code)
   r=subprocess.run([shutil.which('clang'),'-O2','-fsanitize=address,undefined','-I',str(p),str(p/'test.c'),'-o',str(p/'test')],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
   r=subprocess.run([str(p/'test')],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__':unittest.main()
