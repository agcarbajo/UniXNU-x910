// SPDX-License-Identifier: BSD-2-Clause-Patent
#define OPENSSL_SUPPRESS_DEPRECATED
#include <openssl/sha.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <functional>
#include <fstream>
#include <string>
#include "../RootDiagnostics.h"
#include "../X910Layout.h"
using IOReturn=uint32_t;
constexpr IOReturn kIOReturnSuccess=0;
constexpr unsigned kDataMax=131072;
static UfsRootDiagnostics gRootDiagnostic;
// X910: the GPT carries Android "userdata" and "ipadosroot" at the real LBAs; the 17 manifest sits at ipadosroot's
// first block and the 27 manifest (`manifest`) at the 27 root slot. Any other read is a test failure.
static uint8_t header[4096],entries[16384],manifest[4096],manifest17[4096],data17[4096];
static uint64_t userdata=x910::root27FirstLba();
// X910: 27 manifest offsets are measured from the partition start (artifacts/ipados-root27/root27-layout.json).
static constexpr uint64_t B=x910::kRoot27Base;
static unsigned reads;
static bool failRead;
static IOReturn hostRead4k(uint8_t,uint64_t lba,uint32_t blocks,void *out) {
  ++reads; if(failRead) return 1;
  if(lba==1 && blocks==1) memcpy(out,header,4096);
  else if(lba==2 && blocks<=4) memcpy(out,entries,blocks*4096);
  else if(lba==userdata && blocks==1) memcpy(out,manifest,4096);
  else if(lba==x910::kPartitionFirstLba && blocks==1) memcpy(out,manifest17,4096);
  else if(lba==x910::kIos17DataFirstLba && blocks==1) memcpy(out,data17,4096);
  else { fprintf(stderr,"unexpected read lba=%llu blocks=%u\n",(unsigned long long)lba,blocks); assert(false); }
  return 0;
}
#include "../RootLayout.h"
static void put32(uint8_t *p,uint32_t v) { for(unsigned i=0;i<4;++i)p[i]=uint8_t(v>>(i*8)); }
static void put64(uint8_t *p,uint64_t v) { for(unsigned i=0;i<8;++i)p[i]=uint8_t(v>>(i*8)); }
static void checksums() {
  SHA256(manifest,4064,manifest+4064);
  SHA256(manifest17,4064,manifest17+4064);
  put32(header+88,rootCrc32(entries,32*128));
  put32(header+16,rootCrc32(header,92,true));
}
static void name(uint8_t *entry,const char *text) {
  memset(entry+56,0,72); for(unsigned i=0;text[i];++i)entry[56+2*i]=uint8_t(text[i]);
}
static constexpr uint64_t kLast=x910::kPartitionLastLba+64;   // last usable LBA of the synthetic LUN 0
static void fixture() {
  memset(header,0,sizeof(header)); memset(entries,0,sizeof(entries)); memset(manifest,0,sizeof(manifest));
  memset(manifest17,0,sizeof(manifest17)); memset(data17,0,sizeof(data17));
  reads=0; failRead=false; userdata=x910::root27FirstLba();
  memcpy(header,"EFI PART",8); put32(header+8,0x10000);put32(header+12,92);
  put64(header+24,1);put64(header+32,kLast+5);put64(header+40,6);put64(header+48,kLast);
  put64(header+72,2);put32(header+80,32);put32(header+84,128);
  // Entry 0: ipadosroot (sda37). Entry 1: Android userdata (sda34), which must never be selected.
  memcpy(entries,x910::kPartitionType,16); entries[16]=2;
  put64(entries+32,x910::kPartitionFirstLba);put64(entries+40,x910::kPartitionLastLba); name(entries,"ipadosroot");
  entries[128]=3; entries[144]=4; put64(entries+128+32,8);put64(entries+128+40,x910::kPartitionFirstLba-1); name(entries+128,"userdata");
  // The iOS 17 root image at the partition start: SHNGROOT v1, OS at 1 MiB, SystemOS, 8948 MiB in all.
  memcpy(manifest17,"SHNGROOT",8);put32(manifest17+8,1);put32(manifest17+12,2);put64(manifest17+16,x910::kIos17RootEnd);
  put64(manifest17+24+32,0x100000);put64(manifest17+24+40,6077580800ULL);
  put64(manifest17+24+128+32,0x16a600000ULL);put64(manifest17+24+128+40,3303014400ULL);
  memcpy(data17,"SHNGDATA",8);
  memcpy(manifest,"SHNGROOT",8);put32(manifest+8,1);put32(manifest+12,2);put64(manifest+16,B+65536);
  for(unsigned i=0;i<2;++i) {
    uint8_t *e=manifest+24+i*128;strcpy(reinterpret_cast<char *>(e),i?"SystemOS":"OS");
    put64(e+32,B+4096+i*16384);put64(e+40,8192+512);put32(e+48,512);put32(e+52,1);
  }
  checksums();
}
static void expect(const std::function<void()> &change,bool gpt,uint32_t status,bool rehash=true) {
  fixture();change();if(rehash)checksums();RootLayout layout;const char *why=nullptr;
  bool result=findRootLayout(&layout,&why);
  if(result!=gpt) fprintf(stderr,"expected gpt=%d got %d (%s)\n",gpt,result,why?why:"");
  assert(result==gpt);if(gpt)assert(layout.manifestStatus==status);
  if(!result || status)assert(layout.windows==0);
}
int main(int argc,char **argv) {
  assert(rootCrc32(reinterpret_cast<const uint8_t *>("123456789"),9)==0xcbf43926);
  expect([]{},true,0);
  expect([]{header[16]^=1;},false,0,false);
  expect([]{entries[16]^=1;},false,0,false);
  expect([]{put32(header+12,4097);},false,0);
  expect([]{put64(header+24,2);},false,0);
  expect([]{put32(header+20,1);},false,0);
  expect([]{put32(header+80,129);},false,0);
  expect([]{put64(header+32,UINT64_MAX);},false,0);
  expect([]{put64(header+40,2);},false,0);
  expect([]{put64(header+48,511);},false,0);
  expect([]{put64(entries+32,1);},false,0);
  expect([]{put64(entries+40,UINT64_MAX);},false,0);
  expect([]{entries[0]=0;},false,0);
  expect([]{memcpy(entries+128,entries,128);},false,0);
  expect([]{memcpy(entries+128,entries,128);put64(entries+40,100);put64(entries+128+32,101);},false,0);
  expect([]{failRead=true;},false,0);
  expect([]{manifest[0]^=1;},true,1);
  expect([]{put32(manifest+12,5);},true,2);
  expect([]{manifest[4064]^=1;},true,3,false);
  expect([]{put64(manifest+16,UINT64_MAX);},true,4);
  expect([]{put64(manifest+24+32,0);},true,4);
  expect([]{put64(manifest+24+40,UINT64_MAX-511);},true,4);
  expect([]{put64(manifest+24+40,512+1);},true,4);
  expect([]{put64(manifest+24+128+32,B+8192);},true,6);
  expect([]{strcpy(reinterpret_cast<char *>(manifest+24+128),"OS");},true,5);
  expect([]{memset(manifest+24,'A',32);},true,5);
  expect([]{manifest[24]='\n';},true,5);
  expect([]{manifest[24]=0;},true,5);
  expect([]{put32(manifest+24+48,4096);},true,7);
  expect([]{put32(manifest+24+52,0);},true,7);
  // A final physical 4K read may include padding, but cannot enter another window.
  expect([]{put64(manifest+24+40,4096+512);put64(manifest+24+128+32,B+8192);},true,6);
  // Version 2: data objects (flags 3, 4096-byte blocks) are kept apart from the windows.
  auto object=[](unsigned slot,const char *name,uint64_t offset,uint64_t size){
    uint8_t *e=manifest+24+slot*128;memset(e,0,128);strcpy(reinterpret_cast<char *>(e),name);
    put64(e+32,B+offset);put64(e+40,size);put32(e+48,4096);put32(e+52,3);
  };
  {
    fixture();put32(manifest+8,2);put32(manifest+12,4);
    object(2,"OS.vroot",40960,4064);object(3,"SystemOS.vroot",45056,8192);checksums();
    RootLayout layout;const char *why=nullptr;
    assert(findRootLayout(&layout,&why) && layout.manifestStatus==0 && layout.windows==2 && layout.objects==2);
    assert(!strcmp(layout.object[0].name,"OS.vroot") && layout.object[0].size==4064 && layout.object[1].offset==B+45056);
  }
  expect([&]{put32(manifest+12,3);object(2,"OS.vroot",40960,4096);},true,7);           // objects need version 2
  expect([&]{put32(manifest+8,2);put32(manifest+12,1);object(0,"OS.vroot",40960,4096);},true,7);  // no window
  expect([&]{put32(manifest+8,2);put32(manifest+12,3);object(2,"OS.vroot",8192,4096);},true,6);   // overlaps a window
  expect([&]{put32(manifest+8,2);put32(manifest+12,3);object(2,"OS",40960,4096);},true,5);        // name taken
  expect([&]{put32(manifest+8,2);put32(manifest+12,9);},true,2);
  expect([&]{put32(manifest+8,2);put32(manifest+12,3);object(2,"OS.vroot",40960,4096);put32(manifest+24+256+48,512);},true,7);
  // ---- X910: partition selection ----
  {
    fixture();checksums();RootLayout layout;const char *why=nullptr;
    assert(findRootLayout(&layout,&why) && layout.manifestStatus==0 && layout.windows==2);
    assert(layout.partitionFirst==x910::kPartitionFirstLba && layout.partitionLast==x910::kPartitionLastLba);
    assert(layout.userdataFirst==x910::kPartitionFirstLba && layout.manifestLba==x910::root27FirstLba() && layout.userdataLast==x910::root27LastLba());
    assert(layout.ios17Manifest==1 && layout.ios17ImageBytes==x910::kIos17RootEnd);
    assert(layout.ios17DataMagic0==0x474e4853U && layout.ios17DataMagic1==0x41544144U);   // "SHNGDATA"
  }
  auto refused=[](const std::function<void()> &change,const char *reason){
    fixture();change();checksums();RootLayout layout;const char *why="";
    bool ok=findRootLayout(&layout,&why);
    if(ok||!strstr(why,reason)) fprintf(stderr,"expected refusal '%s', got ok=%d why='%s'\n",reason,ok,why);
    assert(!ok && strstr(why,reason) && layout.windows==0);
  };
  refused([]{name(entries,"userdata2");},"no ipadosroot");                        // only Android userdata: refused, never used
  refused([]{memset(entries,0,128);},"no ipadosroot");
  refused([]{name(entries,"ipadosroo");},"no ipadosroot");                        // prefix
  refused([]{name(entries,"ipadosroot2");},"no ipadosroot");                      // longer name
  refused([]{name(entries,"IPADOSROOT");},"no ipadosroot");
  refused([]{entries[57]=1;},"no ipadosroot");                                    // UTF-16 high byte
  refused([]{name(entries+128,"ipadosroot");},"duplicate ipadosroot");
  // ipadosroot at Android userdata's place (a renamed partition): refused by the exact bounds.
  refused([]{put64(entries+32,8);put64(entries+40,x910::kPartitionFirstLba-1);name(entries+128,"other");
             put64(entries+128+32,x910::kPartitionFirstLba);put64(entries+128+40,x910::kPartitionLastLba);},"bounds differ");
  refused([]{put64(entries+40,x910::kPartitionLastLba+1);},"bounds differ");
  refused([]{put64(entries+32,x910::kPartitionFirstLba+1);},"bounds differ");
  refused([]{entries[3]^=1;},"type GUID");
  // ---- X910: the iOS 17 manifest must end inside [0, 8948 MiB) ----
  refused([]{put64(manifest17+16,x910::kIos17RootEnd+4096);},"exceeds its protected region");
  refused([]{put64(manifest17+24+128+40,3303014400ULL+0x200000);},"exceeds its protected region");
  refused([]{put32(manifest17+8,3);},"version/count");
  refused([]{put64(manifest17+16,0);},"exceeds");
  {
    fixture();checksums();manifest17[100]^=1;RootLayout layout;const char *why="";   // hash no longer matches
    assert(!findRootLayout(&layout,&why) && strstr(why,"iOS 17 manifest hash"));
  }
  {
    fixture();memset(manifest17,0,4096);checksums();memset(manifest17,0,4096);       // no 17 image: nothing to keep clear but the fixed range
    RootLayout layout;const char *why=nullptr;
    assert(findRootLayout(&layout,&why) && layout.manifestStatus==0 && layout.ios17Manifest==0);
  }
  // ---- X910: the 27 manifest stays inside its 16 GiB slot ----
  expect([]{put64(manifest+16,B+x910::kRoot27Bytes+4096);},true,4);           // image ends past the slot
  expect([]{put64(manifest+24+32,B);},true,4);                                  // window over the manifest block
  expect([]{put64(manifest+24+32,8*x910::kGiB);},true,4);                       // window below the slot (17 side)
  expect([]{put64(manifest+24+32,4096);},true,4);                               // slot-relative offset (wrong contract)
  expect([]{put64(manifest+16,65536);},true,4);                                 // slot-relative image_bytes (wrong contract)
  {
    fixture();put64(manifest+16,B+x910::kRoot27Bytes);put64(manifest+24+128+32,B+x910::kRoot27Bytes-8192);put64(manifest+24+128+40,8192);
    checksums();RootLayout layout;const char *why=nullptr;
    assert(findRootLayout(&layout,&why) && layout.manifestStatus==0 && layout.window[1].offset+8192==B+x910::kRoot27Bytes);
  }
  // No 27 manifest (the slot is still blank): GPT fine, nothing to publish.
  expect([]{memset(manifest,0,4096);},true,1,false);

  // Bounded mutation pass checks parser memory safety, not semantic correctness.
  for(unsigned i=0;i<2048;++i) {
    fixture(); unsigned at=(i*313)%4064;manifest[at]^=uint8_t(1+(i%255));checksums();
    RootLayout layout;const char *why=nullptr;(void)findRootLayout(&layout,&why);
  }
  if(argc==2) {
    fixture();std::ifstream f(argv[1],std::ios::binary);f.read(reinterpret_cast<char *>(manifest),4096);assert(f.gcount()==4096);
    // The synthetic GPT is the X910 one; the image's manifest is read at the 27 root slot.
    SHA256(manifest17,4064,manifest17+4064);
    put32(header+88,rootCrc32(entries,32*128));put32(header+16,rootCrc32(header,92,true));
    RootLayout layout;const char *why=nullptr;
    if(!findRootLayout(&layout,&why) || layout.manifestStatus) fprintf(stderr,"real manifest: why=%s status=%u\n",why?why:"",layout.manifestStatus);
    assert(findRootLayout(&layout,&why) && layout.manifestStatus==0 && layout.windows==2);
    for(unsigned i=0;i<layout.windows+layout.objects;++i){const RootWindow &w=i<layout.windows?layout.window[i]:layout.object[i-layout.windows];
      printf("  %-15s offset=%#llx size=%llu absolute LBA %llu\n",w.name,(unsigned long long)w.offset,(unsigned long long)w.size,
             (unsigned long long)((layout.userdataFirst*4096+w.offset)/4096));}
    printf("  image_bytes=%llu objects=%u manifest LBA %llu\n",(unsigned long long)layout.imageBytes,layout.objects,(unsigned long long)layout.manifestLba);
    printf("PASS: existing root image's 4096-byte manifest, OS=%llu SystemOS=%llu; synthetic GPT uses recorded geometry, no full-image rehash\n",
           (unsigned long long)layout.window[0].size,(unsigned long long)layout.window[1].size);
  }
  for(unsigned i=0;i<1024;++i) {
    fixture(); unsigned at=(i*211)%4064;manifest17[at]^=uint8_t(1+(i%255));checksums();
    RootLayout layout;const char *why=nullptr;
    if(findRootLayout(&layout,&why)) assert(layout.ios17ImageBytes<=x910::kIos17RootEnd);
  }
  puts("PASS: GPT CRC/geometry/partition faults, manifest hashes/names/attributes/overlap/overflow, version 2 objects, 2048 bounded mutations");
  puts("PASS: X910 ipadosroot exact name/bounds/type, userdata never selected, iOS 17 manifest bounded to 8948 MiB, 27 slot bounds, 1024 17-manifest mutations");
}
