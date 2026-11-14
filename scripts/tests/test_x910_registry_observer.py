from pathlib import Path
import shutil,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_prepare_registry_observer import instrument
class RegistryObserverTests(unittest.TestCase):
 def test_lookup_objects_locking_and_null_results_preserved(self):
  methods='''
OSObject *
IORegistryEntry::getProperty( const OSSymbol * aKey) const
{
 OSObject *obj;
 PLOCK;
 obj=getPropertyTable()->getObject(aKey);
 PUNLOCK;
	return obj;
}
IORegistryEntry *
IORegistryEntry::fromPath(const char *path, int plane)
{
 if(!path) { return NULL; }
 if(!plane) { return NULL; }
 path="changed after parsing";
 return &entry;
}
'''
  source='''#include <cassert>
#include <cstring>
#include <cstddef>
static int events,last_kind,last_present,locks;
extern "C" void x910_registry_event(unsigned k,unsigned p) {events++;last_kind=k;last_present=p;}
struct OSSymbol { const char *key;bool isEqualTo(const char *s)const{return !strcmp(s,key);} };
struct OSObject {} value;
struct Table {OSObject *result;OSObject *getObject(const OSSymbol*){return result;} } table;
struct IORegistryEntry {OSObject *getProperty(const OSSymbol*)const;Table *getPropertyTable()const{return &table;}static IORegistryEntry *fromPath(const char*,int);} entry;
#define PLOCK (++locks)
#define PUNLOCK (--locks)
'''+instrument(methods)+'''
int main(void) {
 OSSymbol product={"product-id"},other={"private_other_key"};
 table.result=&value;assert(entry.getProperty(&product)==&value && events==1 && last_kind==2 && last_present==1 && locks==0);
 table.result=nullptr;assert(entry.getProperty(&product)==nullptr && events==2 && last_present==0 && locks==0);
 assert(entry.getProperty(&other)==nullptr && events==2 && locks==0);
 assert(IORegistryEntry::fromPath("IODeviceTree:/product",1)==&entry && events==3 && last_kind==1 && last_present==1);
 assert(IORegistryEntry::fromPath("IODeviceTree:/product",0)==nullptr && events==4 && last_present==0);
 assert(IORegistryEntry::fromPath(nullptr,1)==nullptr && events==4);
 assert(IORegistryEntry::fromPath("other/private/path",1)==&entry && events==4);
}
'''
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.cpp').write_text(source)
   r=subprocess.run([shutil.which('clang++'),'-std=c++17','-fsanitize=address,undefined',str(p/'test.cpp'),'-o',str(p/'test')],capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr);subprocess.run([str(p/'test')],check=True,capture_output=True)
 def test_unknown_source_rejected(self):
  with self.assertRaises(ValueError):instrument('unexpected')
if __name__=='__main__':unittest.main()
