from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_prepare_postiokit_units import instrument
ROOT=Path(__file__).resolve().parents[2]

class PostIOKitTests(unittest.TestCase):
    def test_unexpected_source_rejected(self):
        for name in ('systemcalls.c','bsd_arm64.c','kern_exit.c'):
            with self.assertRaises(ValueError): instrument(name,'unexpected')

    def test_syscall_original_operation_and_return_preserved(self):
        source='''
void
unix_syscall(void) {
\tAUDIT_SYSCALL_ENTER(code, proc, uthread);
 error = original_syscall(proc, args, retval);
\tarm_prepare_syscall_return(callp, state, uthread, error);
}
void continuation(void) {
\tarm_prepare_syscall_return(callp, regs, uthread, error);
}
'''
        result=instrument('systemcalls.c',source)
        self.assertIn('error = original_syscall(proc, args, retval);',result)
        self.assertEqual(result.count('arm_prepare_syscall_return('),2)
        self.assertNotIn('retval, error',result)
        self.assertIn('x910_post_event(3, 9, code, (unsigned int)error)',result)

    def test_exit_original_call_preserved(self):
        source='\nint\nexit1(proc_t p, int rv, int *retval)\n{\n\treturn exit1_internal(p, rv, retval, FALSE, TRUE, 0);\n}'
        result=instrument('kern_exit.c',source)
        self.assertIn('return exit1_internal(p, rv, retval, FALSE, TRUE, 0);',result)
        self.assertEqual(result.count('x910_post_event(5, 9, 1, (unsigned int)rv);'),1)

    def test_mach_port_values_are_reduced_to_presence(self):
        source='\nvoid\nmach_syscall(void) {\n\tretval = mach_call(&args);\nskip_machcall:\n\tarm_set_mach_syscall_ret(state, retval);\n}'
        result=instrument('bsd_arm64.c',source)
        self.assertIn('mach_trap_returns_port ? (retval != 0) : (unsigned int)retval',result)
        self.assertEqual(result.count('retval = mach_call(&args);'),1)
        self.assertIn('arm_set_mach_syscall_ret(state, retval);',result)

    def test_ams_classifier_fixed_states(self):
        cc=shutil.which('clang')
        if not cc:self.skipTest('clang missing')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            code='''#include <assert.h>
#include "HEADER"
int main(void) {
 assert(x910_ams_state("AMSBagNetworkTask [A476D151] Encoding request for URL: https://bag.itunes.apple.com/bag.xml")==1);
 assert(x910_ams_state("AMSBagNetworkTask [A476D151] Finished")==2);
 assert(x910_ams_state("AMSBagNetworkTask [A476D151] Failed secret_token")==3);
 assert(x910_ams_state("irrelevant private account value")==0);
 assert(x910_ams_state("XPC connection unavailable")==6);
 assert(x910_ams_state(0)==0);
}
'''.replace('HEADER',str(ROOT/'tools/x910-helper/amsdiag_state.h'))
            (p/'test.c').write_text(code)
            subprocess.run([cc,'-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True,capture_output=True)
            subprocess.run([str(p/'test')],check=True,capture_output=True)

    def test_metadata_freeze_does_not_wait_for_blocking_cancel(self):
        import os
        helper=(ROOT/'tools/x910-helper/x910-helper.m').read_text()
        start=helper.index('        void (^finishCapture)(void) = ^{')
        end=helper.index('        if (metadataOnly) gAmsDiagFinish',start)
        body=helper[start:end]
        fields='seen lines pathValid procNameFallback pidUnresolved unknownSampled unknownSuppressed nameMismatch filtered invalidEntry invalidOffset invalidHeader invalidTimestamp decodeError'.split()
        code=r'''#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <assert.h>
static int gAmsDiagActive=1;
#define report(...) ((void)0)
static void amsDiagStore(NSMutableArray *r,NSString *s) { @synchronized(r) { [r addObject:s]; } }
int main(void) { @autoreleasepool {
 __block int metadataClosed=0;
 bool metadataOnly=true;
 NSMutableArray *metadataRecords=[NSMutableArray array];
 NSString *names=@"fixed"; unsigned seconds=10,flags=0;
 COUNTERS
 dispatch_semaphore_t started=dispatch_semaphore_create(0),release=dispatch_semaphore_create(0);
 void *stream=(void*)1;
 void (^cancel)(void*)=^(void *p) { dispatch_semaphore_signal(started);dispatch_semaphore_wait(release,DISPATCH_TIME_FOREVER); };
 BODY
 finishCapture();
 assert(metadataClosed==1 && gAmsDiagActive==0 && metadataRecords.count==1);
 assert(dispatch_semaphore_wait(started,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC))==0);
 finishCapture(); assert(metadataRecords.count==1);
 dispatch_semaphore_signal(release);
 } return 0; }
'''.replace('COUNTERS','uint64_t '+','.join(x+'=0' for x in fields)+';').replace('BODY',body)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'test.m').write_text(code)
            env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
            subprocess.run(['/usr/bin/xcrun','-sdk','macosx','clang','-fobjc-arc','-fblocks','-framework','Foundation',str(p/'test.m'),'-o',str(p/'test')],env=env,check=True,capture_output=True)
            subprocess.run([str(p/'test')],check=True,capture_output=True,timeout=10)

if __name__=='__main__':unittest.main()
