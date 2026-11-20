import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import x910_fairplay_iokit_source_audit as audit
from x910_prepare_iokit_observer import instrument
from x910_package_iokit_helper import extend_trustcache, package
from x910_relink_iokit_observer import normalized

ROOT = Path(__file__).resolve().parents[2]

class ObserverTests(unittest.TestCase):
    def test_known_out_layout_before_directory_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'UniXNU-ipados27/out/x910/os/config/tree/.cache/xnu-work/iokit/Kernel'
            folder.mkdir(parents=True)
            (folder / 'IOUserClient.cpp').write_text('is_io_service_open_extended()')
            with patch.object(audit, 'MAX_DIRS', 1):
                report = audit.scan_root(root)
            self.assertEqual(len(report['source_candidates']), 1)
            self.assertNotIn(str(root), json.dumps(report))

    def test_known_layout_symlink_ancestor_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / 'private/iokit/Kernel'
            real.mkdir(parents=True)
            (real / 'IOUserClient.cpp').write_text('is_io_service_open_extended()')
            out = root / 'UniXNU/out/feeds'
            out.mkdir(parents=True)
            (out / 'xnu-link').symlink_to(root / 'private', target_is_directory=True)
            with patch.object(audit, 'MAX_DIRS', 1):
                self.assertEqual(audit.scan_root(root)['source_candidates'], [])

    def test_trust_bundle_preserves_modules(self):
        original_module = struct.pack('<I16sI', 2, bytes(16), 1) + b'a'*20 + bytes([2,0,0,0])
        bundle = struct.pack('<II', 1, 8) + original_module
        updated = extend_trustcache(bundle, b'b'*20)
        count, first, second = struct.unpack_from('<III', updated)
        self.assertEqual(count, 2)
        self.assertEqual(updated[first:second], original_module)
        self.assertEqual(updated[second+24:second+44], b'b'*20)
        with self.assertRaises(ValueError):
            extend_trustcache(bundle[:-1], b'b'*20)

    def test_addon_only_changes_exact_helper_entry(self):
        import zlib
        def record(name, body):
            raw = name.encode() + bytes(1)
            packed = zlib.compress(body, 9)
            return struct.pack('<IIQQ',len(raw),0o755,len(body),len(packed))+raw+bytes(-len(raw)%8)+packed+bytes(-len(packed)%8)
        other = record('original-apple-binary', b'fixed-original-bytes')
        body = other + record('wifi-bin/x910-helper', b'old-helper')
        addon = b'NGPUADD2' + struct.pack('<IIQ',2,0,24+len(body)) + body
        changed = package(addon, b'new-helper')
        self.assertEqual(changed[24:24+len(other)], other)
        self.assertNotEqual(changed, addon)
        self.assertEqual(struct.unpack_from('<Q',changed,16)[0],len(changed))

    def test_shape_mismatch_fails_closed(self):
        with self.assertRaises(ValueError):
            instrument('unexpected source', Path('/observer.h'))

    def test_actual_observer_return_values_capacity_and_publication(self):
        compiler = shutil.which('clang++')
        if not compiler:
            self.skipTest('clang++ unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'sys').mkdir(); (p/'mach').mkdir(); (p/'kern').mkdir()
            (p/'kern/thread.h').write_text('')
            (p/'kern/task.h').write_text('')
            (p/'kern/backtrace.h').write_text('')
            (p/'sys/sysctl.h').write_text('')
            (p/'mach/mach_time.h').write_text('')
            unit = r'''
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <cerrno>
#include <string>
#include <thread>
#include <vector>
#include <sys/mman.h>
#include <unistd.h>
static bool fail_allocation;
static void *IOMallocZero(size_t n) { return fail_allocation ? nullptr : calloc(1,n); }
static void IOFree(void *p, size_t) { free(p); }
using kern_return_t = int32_t;
static const char *test_name = "control";
static void proc_selfname(char *b, int n) { snprintf(b,n,"%s",test_name); }
static int test_pid = 42;
static int proc_selfpid() { return test_pid; }
static void *current_thread() { return nullptr; }
static uint64_t test_tid=123;
static uint64_t thread_tid(void *) { return test_tid; }
static int test_receiver;
static int *proc_find(int pid) { test_receiver=pid; return &test_receiver; }
static const char *proc_best_name(int *pid) { return *pid==44?"fairplaydeviceidentityd":"opaque"; }
static void proc_rele(int *) {}
static uint64_t mach_absolute_time() { return 1234; }
extern "C" int x910_software_aes_metadata(char *p, size_t n) { return snprintf(p,n,"software_aes_v1 kat=1\\n"); }
extern "C" { uintptr_t vm_kernel_slide=0; }
struct fake_task { uintptr_t mach_header_vm_address = 0x100000000; } task;
extern "C" uintptr_t x910_post_main_base(void) { return task.mach_header_vm_address; }
struct backtrace_user_info { int btui_error; };
#define BTUINFO_INIT backtrace_user_info{0}
static unsigned unwinds;
static unsigned backtrace_user(uintptr_t *b,unsigned n,const void *,backtrace_user_info *i) {
 ++unwinds; assert(n==12); i->btui_error=0;
 b[0]=0x180000000; b[1]=0xabcd000000000000ULL | (task.mach_header_vm_address+0x1234); b[2]=task.mach_header_vm_address-4; return 3;
}
struct sysctl_req { void *newptr = nullptr; std::string out; };
static int copy_out(sysctl_req *r, const void *p, int n) { r->out.append((const char*)p,n); return 0; }
#define SYSCTL_HANDLER_ARGS (sysctl_req *req)
#define SYSCTL_OUT(r,p,n) copy_out(r,p,n)
#define SYSCTL_IN(r,p,n) (memcpy(p,(r)->newptr,n),0)
#define SYSCTL_PROC(...)
#include "OBSERVER_HEADER"
int main() {
  uint32_t module=99,offset=99;
  x910_dispatch_classify(0xfffffe0008c61670ULL+0x1234,&module,&offset);
  assert(module==0 && offset==0);
  x910_dispatch_classify(0xfffffff007004000ULL+0x1234,&module,&offset);
  assert(module==2 && offset==0x1234);
  x910_dispatch_classify(0x1234,&module,&offset); assert(module==0 && offset==0);
  vm_kernel_slide=0x100000;
  x910_dispatch_classify(0xfffffff009c61670ULL+0x100000,&module,&offset);
  assert(module==2 && offset==0x2c5d670);vm_kernel_slide=0;
  uintptr_t fp_caller=0xfffffff009c61670ULL+0x20;
  assert(x910_boot_caller(fp_caller)==1 && x910_boot_caller(0x1234)==0);
  x910_boot_clock(0x1234,0);assert(x910_boot_count==0);
  x910_boot_clock(fp_caller,0);assert(x910_boot_count==1 && x910_boot_events[0].value==0);
  std::thread bootio([&]{for(int i=0;i<30;i++)x910_boot_io_event(fp_caller,9,1);});
  std::thread bootclock([&]{for(int i=0;i<30;i++)x910_boot_clock(fp_caller,1794600000);});
  bootio.join();bootclock.join();assert(x910_boot_count==16 && x910_boot_fullmask==6);
  for(unsigned i=0;i<16;i++)assert(x910_boot_events[i].ready==1 && x910_boot_events[i].caller==0x20);
  const uint32_t values[] = {0,1,0xe00002c2u,0xffffffffu,0x7fffffffu};
  for(auto v: values) { X910IOTrace t(1,0); assert((uint32_t)t.finish((int32_t)v) == v); }
  assert(x910_io_count == 0); // Exact process filtering; no records for control.
  test_name = "fairplayd.A2";
  fail_allocation = true;
  { X910IOTrace t(1,0); assert(t.finish(-7) == -7); }
  assert(x910_io_count == 0 && x910_io_allocation_failed == 1);
  fail_allocation = false;
  for(auto v: values) {
    X910IOTrace t(1,7);
    assert((uint32_t)t.finish((int32_t)v, (int32_t)0xe00002c2u) == v);
  }
  assert(x910_io_count == 10);
  assert(x910_io_events[1].transport == 0 && x910_io_events[1].result == 0xe00002c2u);
  assert(x910_io_events[1].valid == 1);
  sysctl_req forbidden; forbidden.newptr = &forbidden;
  assert(x910_io_read(&forbidden) == EPERM);
  sysctl_req read; assert(x910_io_read(&read) == 0);
  assert(read.out.find("pid=42") != std::string::npos);
  auto before = x910_io_count;
  x910_post_event(3,9,202,22); assert(x910_io_count == before);
  { X910IOTrace t(2,21); assert(t.finish(-7)==-7); }
  assert(x910_post_pids[0] == 0);
  { X910IOTrace t(2,21); assert(t.finish(0)==0); }
  assert(x910_post_pids[0] == 42);
  x910_post_event(3,9,202,22);
  assert(x910_io_events[x910_io_count-1].transport == 22);
  test_pid=43; { X910IOTrace t(2,21); assert(t.finish(0)==0); }
  assert(x910_post_pids[1] == 43);
  test_pid=44; { X910IOTrace t(2,21); assert(t.finish(0)==0); }
  before=x910_io_count; x910_post_event(3,9,202,22); assert(x910_io_count==before);
  test_pid=42; x910_post_event(5,9,1,0); before=x910_io_count;
  assert(unwinds==3);
  assert(x910_io_events[before-1].operation==10 && x910_io_events[before-1].phase==1);
  assert(x910_io_events[before-1].transport==0x1234);
  x910_post_event(5,9,1,0); assert(unwinds==3 && x910_io_count==before);
  x910_post_event(3,9,202,22); assert(x910_io_count==before);
  { X910IOTrace t(2,22); t.shape(6,16,0); t.shape(7,8,0); }
  assert(x910_io_events[x910_io_count-2].operation==9);
  assert(x910_io_events[x910_io_count-2].transport==16);
  assert(x910_io_events[x910_io_count-1].transport==8);
  before=x910_io_count; x910_crypto_event(1,7); assert(x910_io_count==before);
  { X910IOTrace t(2,21); t.phase(5);
    before=x910_io_count; x910_crypto_event(1,0xe00002c2u);
    assert(x910_io_count==before+1 && x910_io_events[before].operation==12);
    assert(x910_io_events[before].transport==0xe00002c2u);
    test_pid=999; before=x910_io_count; x910_crypto_event(2,0); assert(x910_io_count==before);
    test_pid=42; before=x910_io_count;
    x910_boot_io_event(fp_caller,9,0);assert(x910_io_count==before+1);
    assert(x910_io_events[before].operation==19 && x910_io_events[before].transport==0);
    before=x910_io_count;x910_boot_io_event(0x1234,9,1);assert(x910_io_count==before);
    before=x910_io_count;x910_aes_request_event(2001,1,0xe00002c7u);
    assert(x910_io_count==before+1 && x910_io_events[before].operation==20 && x910_io_events[before].argument==2001);
    assert(x910_io_events[before].transport==0xe00002c7u && x910_io_events[before].result==1);
    assert(t.finish(-7)==-7);
  }
  before=x910_io_count; x910_crypto_event(2,0); assert(x910_io_count==before);
  { X910IOTrace t(1,0); t.phase(2); before=x910_io_count;
    x910_registry_event(1,0); assert(x910_io_count==before+1);
    assert(x910_io_events[before].operation==14 && x910_io_events[before].transport==0);
    assert(t.finish(0)==0);
  }
  before=x910_io_count; x910_registry_event(2,1); assert(x910_io_count==before);
  { X910IOTrace t(2,22); t.phase(5); before=x910_io_count;
    x910_registry_event(2,7); assert(x910_io_count==before+1 && x910_io_events[before].transport==1);
    assert(t.finish(-7)==-7);
  }
  { // The payload bytes are unreadable; only the verified status word is accessible.
    size_t page=(size_t)sysconf(_SC_PAGESIZE);
    void *area=mmap(nullptr,page*2,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0);
    assert(area!=MAP_FAILED);
    uint8_t *output=(uint8_t*)area+page-0x224;
    uint32_t code=0xe00002c9u; memcpy(output+0x224,&code,4);
    assert(mprotect(area,page,PROT_NONE)==0);
    X910IOTrace t(2,21);t.protocol_status(0,output,0x228,true,true);
    auto &status_event=x910_io_events[x910_io_count-1];
    assert(status_event.operation==16 && status_event.phase==9 && status_event.transport==code && status_event.valid==1);
    t.protocol_status(-7,output,0x228,true,true);assert(x910_io_events[x910_io_count-1].valid==0);
    t.protocol_status(0,output,0x227,true,true);assert(x910_io_events[x910_io_count-1].valid==0);
    t.protocol_status(0,output,0x228,false,true);assert(x910_io_events[x910_io_count-1].valid==0);
    t.protocol_status(0,output,0x228,true,false);assert(x910_io_events[x910_io_count-1].valid==0);
    assert(t.finish(-7)==-7);assert(mprotect(area,page,PROT_READ|PROT_WRITE)==0);
    for(unsigned j=0;j<0x224;++j)assert(output[j]==0);
    uint32_t after_status=0;memcpy(&after_status,output+0x224,4);assert(after_status==code);
    memset(area,0,page*2);
    uint8_t *object=(uint8_t*)area+page-0xd8;
    uintptr_t provider=0x12345678,context=0x87654321;
    memcpy(object+0xd8,&provider,8);memcpy(object+0xe0,&context,8);
    assert(mprotect(area,page,PROT_NONE)==0);
    t.protocol_context(5,object,0xe8,true);
    auto &context_event=x910_io_events[x910_io_count-1];
    assert(context_event.operation==17 && context_event.valid==1 && context_event.transport==1 && context_event.result==1);
    t.protocol_context(9,object,0xe7,true);assert(x910_io_events[x910_io_count-1].valid==0);
    t.protocol_context(9,(void*)1,0xe8,false);assert(x910_io_events[x910_io_count-1].valid==0);
    assert(mprotect(area,page,PROT_READ|PROT_WRITE)==0);
    uintptr_t saved=0;memcpy(&saved,object+0xe0,8);assert(saved==context);
    assert(munmap(area,page*2)==0);
  }
  x910_pre_arm(101);x910_pre_arm(102);x910_pre_arm(103);
  test_pid=101;before=x910_io_count;x910_post_event(3,9,5,2);
  assert(x910_io_count==before+2 && x910_io_events[before].operation==18);
  assert(x910_io_events[before+1].operation==3 && x910_io_events[before+1].transport==2);
  test_pid=103;before=x910_io_count;x910_post_event(3,9,5,2);assert(x910_io_count==before);
  test_pid=101;x910_post_event(5,9,1,0);before=x910_io_count;
  x910_post_event(3,9,5,2);assert(x910_io_count==before);
  test_pid=102;
  {
    unsigned char status_only[0x228]={};
    X910IOTrace t(2,21);
    t.protocol_status(0,status_only,sizeof(status_only),true,true);
    before=x910_io_count;
    x910_post_event(3,9,5,2);
    assert(x910_io_count==before);
    X910IOTrace later(2,34);
    assert(later.finish(-3)==-3 && x910_io_count==before+2);
    x910_post_event(5,9,1,0);
    assert(x910_io_count>before+2);
  }
  test_pid=42;
  {
    uint32_t command=1;
    sysctl_req control; control.newptr=&command;
    assert(x910_mescal_trace_control(&control)==EPERM);
    test_name="x910-helper";
    assert(x910_mescal_trace_control(&control)==0);
    before=x910_io_count;
    test_tid=124;
    x910_post_event(4,9,47,0x10000003);
    assert(x910_io_count==before);
    test_tid=123;
    x910_post_event(4,9,47,0x10000003);
    assert(x910_io_count==before+1 && x910_io_events[before].operation==24 &&
           x910_io_events[before].transport==0x10000003);
    x910_mescal_trace_receiver(44);
    assert(x910_io_count==before+2 && x910_io_events[before+1].operation==25 &&
           x910_io_events[before+1].argument==2 && x910_io_events[before+1].result==0);
    test_name="fairplayd.A2";
    assert(x910_mescal_delivery_class(42)==1);
    assert(x910_mescal_delivery_class(0)==0);
    x910_mescal_delivery_result(1,0,3);
    test_tid=124;
    x910_mescal_vmm_result(1,0);
    test_tid=123;
    x910_post_event(3,9,5,ENOENT);
    assert(x910_io_count==before+5 && x910_io_events[before+2].operation==27 &&
           x910_io_events[before+2].result==3 &&
           x910_io_events[before+3].operation==28 && x910_io_events[before+3].argument==2 &&
           x910_io_events[before+3].result==1 &&
           x910_io_events[before+4].operation==26 && x910_io_events[before+4].transport==ENOENT);
    test_name="x910-helper";
    command=0;
    assert(x910_mescal_trace_control(&control)==0);
    x910_post_event(4,9,47,0);
    x910_mescal_vmm_result(1,0);
    assert(x910_mescal_delivery_class(42)==0 && x910_io_count==before+5);
    test_name="fairplayd.A2";
  }
  std::vector<std::thread> writers;
  for(int i=0;i<8;++i) writers.emplace_back([] { for(int j=0;j<200;++j) {
    X910IOTrace t(2,3); assert(t.finish(-1)==-1);
  }});
  for(auto &t:writers) t.join();
  assert(x910_io_count == X910_IO_CAPACITY && x910_io_full == 1);
  for(int i=0;i<X910_IO_CAPACITY;++i) { auto &e=x910_io_events[i]; assert(e.ready == 1); }
  assert(x910_io_events[1].result == 0xe00002c2u); // Slots never overwritten.
  sysctl_req full; assert(x910_io_read(&full)==0);
  assert(full.out.find("full=1") != std::string::npos);
  assert(full.out.size() < 512*1024);
}
'''.replace('OBSERVER_HEADER', str(ROOT/'diagnostics/iokit-observer/observer.h'))
            (p/'test.cpp').write_text(unit)
            subprocess.run([compiler, '-std=c++17', '-O2', '-pthread', '-fsanitize=address,undefined', '-I', str(p), str(p/'test.cpp'), '-o', str(p/'test')], check=True, capture_output=True)
            subprocess.run([str(p/'test')], check=True, capture_output=True)

if __name__ == '__main__':
    unittest.main()
