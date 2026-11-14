from pathlib import Path
import shutil,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_prepare_crypto_observer import instrument
class CryptoObserverTests(unittest.TestCase):
 def test_original_results_and_evaluation_counts_preserved(self):
  original='''
int
aes_decrypt_key(void)
{
 return provider();
}
int
aes_decrypt_cbc(void)
{
 int rc=iv_status;
 if(rc) { return rc; }
 return provider();
}
'''
  source='''#include <assert.h>
#include <stdint.h>
#include <limits.h>
static int status,iv_status,calls,events;static unsigned last_op,last_status;
static int provider(void) { calls++;return status; }
void x910_crypto_event(unsigned op,unsigned s) { events++;last_op=op;last_status=s; }
'''+instrument(original)+'''
int main(void) {
 int values[]={0,-7,INT_MIN,INT_MAX};
 for(unsigned i=0;i<4;i++) {
  status=values[i];int before=calls,seen=events;
  assert(aes_decrypt_key()==status && calls==before+1 && events==seen+1);
  assert(last_op==1 && last_status==(unsigned)status);
  iv_status=0;before=calls;seen=events;
  assert(aes_decrypt_cbc()==status && calls==before+1 && events==seen+1);
  assert(last_op==2 && last_status==(unsigned)status);
 }
 iv_status=13;int before=calls,seen=events;
 assert(aes_decrypt_cbc()==13 && calls==before && events==seen+1 && last_status==13);
}
'''
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.c').write_text(source);cc=shutil.which('clang')
   subprocess.run([cc,'-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True,capture_output=True)
   subprocess.run([str(p/'test')],check=True,capture_output=True)
 def test_unknown_source_rejected(self):
  with self.assertRaises(ValueError):instrument('unexpected')
if __name__=='__main__':unittest.main()
