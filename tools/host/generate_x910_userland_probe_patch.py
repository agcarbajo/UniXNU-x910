"""Generate C8 observation hooks against the locally verified C7 source chain."""
from pathlib import Path
import difflib,re
ROOT=Path(__file__).resolve().parents[1]
base=ROOT/'artifacts/native-ram-block-diagnostic/c7-patch-chain'
names=['bsd/kern/kern_exec.c','bsd/kern/kern_exit.c','osfmk/arm64/sleh.c']
old={n:(base/n).read_text(encoding='utf-8') for n in names};new=dict(old)
anchor='\tboot_progress_stage("Data mount enter");'
assert new[names[0]].count(anchor)==1
new[names[0]]=new[names[0]].replace(anchor,anchor+'''
\tint x910_probe_seconds=0;
\tif (PE_parse_boot_argn("x910-userland-probe", &x910_probe_seconds, sizeof(x910_probe_seconds))) {
\t\textern void x910_userland_probe_start(unsigned,const volatile int *,const volatile int *,const volatile int *);
\t\tx910_userland_probe_start((unsigned)x910_probe_seconds,&native_owner_data_stage,&native_owner_data_status,&native_owner_data_readonly);
\t}''')
anchor='\t\tint x910_policy_error=x910_boot_watchdog_policy(p, (uint64_t)scratch_addr);'
assert new[names[0]].count(anchor)==1
new[names[0]]=new[names[0]].replace(anchor,'\t\textern void x910_userland_probe_policy(int);\n\t\tx910_userland_probe_policy(-1);\n'+anchor+'\n\t\tx910_userland_probe_policy(x910_policy_error);')
anchor='\tint x910_watchdog_mode=0;'
assert new[names[0]].count(anchor)==1
new[names[0]]=new[names[0]].replace(anchor,'''#if defined(XNU_NATIVE_LEGACY_DISPLAY) && XNU_NATIVE_LEGACY_DISPLAY
\t/* Data is mounted successfully above; finish real display matching before launchd. */
\textern void x910_display_after_data(void);
\tx910_display_after_data();
#endif
'''+anchor)
for anchor,expr,kind in [
 ('\t\tboot_progress_process_stage(proc_getpid(p),p->p_name,"exec MAC policy REFUSED");','imgp->ip_mac_return',2),
 ('\t\tboot_progress_process_stage(proc_getpid(p),p->p_name,error ? "exec process signature REFUSED" : "exec process signature accepted");','error',1)]:
 assert new[names[0]].count(anchor)==1
 new[names[0]]=new[names[0]].replace(anchor,anchor+'\n\t\textern void x910_userland_probe_exec(int,const char *,unsigned,int);\n\t\tx910_userland_probe_exec(proc_getpid(p),p->p_name,'+str(kind)+','+expr+');')
match=re.search(r'\tboot_progress_exit\(proc_getpid\(p\),p->p_name,rv,\n.*?\);',new[names[1]],re.S)
assert match
anchor=match.group(0)
new[names[1]]=new[names[1]].replace(anchor,anchor+'\n\textern void x910_userland_probe_exit(int,const char *,int,unsigned,uint64_t);\n'+anchor.replace('boot_progress_exit','x910_userland_probe_exit'))
# C9: stop at the selected UI exit while its task and reason are still available.
anchor='void\nproc_prepareexit(proc_t p, int rv, boolean_t perf_notify)'
assert new[names[1]].count(anchor)==1
new[names[1]]=new[names[1]].replace(anchor,'#include "X910UIExitProbe.inc"\n\n'+anchor)
anchor=match.group(0).replace('boot_progress_exit','x910_userland_probe_exit')
assert new[names[1]].count(anchor)==1
new[names[1]]=new[names[1]].replace(anchor,anchor+'''
\tx910_ui_exit_probe(proc_getpid(p),p->p_name,rv,
\t    p->p_exit_reason ? p->p_exit_reason->osr_namespace : 0,
\t    p->p_exit_reason ? p->p_exit_reason->osr_code : 0,
\t    exit_reason_get_string_desc(p->p_exit_reason));''')
new['bsd/kern/X910UIExitProbe.inc']=(ROOT/'ci-worktree/ci/X910UIExitProbe.inc').read_text(encoding='utf-8')
new[names[2]]+='\n/* Bounded opt-in report of real userland exec checks and exits. */\n#include "X910UserlandProbe.inc"\n'
anchor='\t\tpanic_with_thread_kernel_state("Invalid kernel stack pointer (probable overflow).", &context->ss);'
assert new[names[2]].count(anchor)==1
new[names[2]]=new[names[2]].replace(anchor,'''\t\textern const char *x910_stack_overflow_report(void *,uint64_t,uint64_t);
\t\tpanic_with_thread_kernel_state(x910_stack_overflow_report(&context->ss,kernel_stack_bottom,round_page(kstackptr)), &context->ss);''')
new[names[2]]+='\n#include "X910StackReport.inc"\n'
new['osfmk/arm64/X910StackReport.inc']=(ROOT/'ci-worktree/ci/X910StackReport.inc').read_text(encoding='utf-8')
new['osfmk/arm64/X910UserlandProbe.inc']=(ROOT/'ci-worktree/ci/X910UserlandProbe.inc').read_text(encoding='utf-8')
patch=''
for n,text in new.items():
 patch+=''.join(difflib.unified_diff(old.get(n,'').splitlines(keepends=True),text.splitlines(keepends=True),fromfile='a/'+n if n in old else '/dev/null',tofile='b/'+n))
(ROOT/'ci-worktree/ci/x910-userland-probe.patch').write_bytes(patch.encode())
print('Generated timed userland observation and opt-in UI exit checkpoint patch')
