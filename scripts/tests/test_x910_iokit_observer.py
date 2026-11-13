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
static bool fail_allocation;
static void *IOMallocZero(size_t n) { return fail_allocation ? nullptr : calloc(1,n); }
static void IOFree(void *p, size_t) { free(p); }
using kern_return_t = int32_t;
static const char *test_name = "control";
static void proc_selfname(char *b, int n) { snprintf(b,n,"%s",test_name); }
static int test_pid = 42;
static int proc_selfpid() { return test_pid; }
static void *current_thread() { return nullptr; }
static uint64_t thread_tid(void *) { return 123; }
static uint64_t mach_absolute_time() { return 1234; }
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
#define SYSCTL_PROC(...)
#include "OBSERVER_HEADER"
int main() {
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
            subprocess.run([compiler, '-std=c++17', '-pthread', '-fsanitize=address,undefined', '-I', str(p), str(p/'test.cpp'), '-o', str(p/'test')], check=True, capture_output=True)
            subprocess.run([str(p/'test')], check=True, capture_output=True)

if __name__ == '__main__':
    unittest.main()
