"""Generate the opt-in sheng launchd bring-up policy as X910 kernel source."""
import difflib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
out = ROOT/'artifacts/native-ram-block-diagnostic/c7-patch-chain'
pin = 'd92e7996b9d407a83b8db486b7f633c651d8683c'
source = subprocess.check_output(['git','-C',str(ROOT/'sources/UniXNU-sheng'),'show',pin+':package/BootWatchdogPolicy.c'],text=True)
old = ' PE_parse_boot_argn("sheng-disable-watchdogd",&enabled,sizeof(enabled));'
assert source.count(old)==1
source = source.replace(old,' int supplied=PE_parse_boot_argn("sheng-disable-watchdogd",&enabled,sizeof(enabled));')
old = ' if(!enabled && !jobs[0] && !lite)return 0;'
assert source.count(old)==1
source = source.replace(old,' if(!enabled && !jobs[0] && !lite && !supplied)return 0;')
out.mkdir(parents=True,exist_ok=True)
(out/'policy-source.c').write_bytes(source.encode())
# Namespace only C identifiers; the standard boot arguments and plist keys stay literal.
names = ['policy_head','policy_watchdogd','policy_tail','lite_jobs','policy','jobs','sheng_watchdog_policy_status','sheng_boot_setup_reset','append_job','sheng_boot_watchdog_policy']
mapped = {name:'x910_wd_'+name for name in names}
mapped['sheng_boot_watchdog_policy']='x910_boot_watchdog_policy'
index=source.index('static const char policy_head')
inc='// Derived from sheng '+pin+' (MIT); explicit flag 0 writes an empty override.\n'+source[:index]
inc+=''.join('#define '+name+' '+mapped[name]+'\n' for name in names)
inc+=source[index:].rstrip()+'\n'
inc+=''.join('#undef '+name+'\n' for name in reversed(names))
name='bsd/kern/kern_exec.c'
base=(ROOT/'artifacts/native-ram-block-diagnostic/c5-patch-chain'/name).read_text()
old='\tif (data_error) panic("X910 DATA MOUNT: err=%d stage=%d readonly=%d dev=%x seed=%llx path=%s", data_error, native_owner_data_stage, native_owner_data_readonly, (unsigned)native_owner_data_device, (unsigned long long)native_owner_data_seed_size, native_owner_data_device_path);'
assert base.count(old)==1
new=old+'''
\tint x910_watchdog_mode=0;
\tif (PE_parse_boot_argn("sheng-disable-watchdogd", &x910_watchdog_mode, sizeof(x910_watchdog_mode)) &&
\t    (x910_watchdog_mode==0 || x910_watchdog_mode==1)) {
\t\textern int x910_boot_watchdog_policy(void *, uint64_t);
\t\tint x910_policy_error=x910_boot_watchdog_policy(p, (uint64_t)scratch_addr);
\t\tif (x910_policy_error) panic("X910 WATCHDOG POLICY: error=%d mode=%d", x910_policy_error, x910_watchdog_mode);
\t}'''
changed=base.replace(old,new)+'\n/* Explicit mutable-Data launch policy, applied before original launchd exec. */\n#include "X910WatchdogPolicy.inc"\n'
patch=''.join(difflib.unified_diff(base.splitlines(keepends=True),changed.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
patch+=''.join(difflib.unified_diff([],inc.splitlines(keepends=True),fromfile='/dev/null',tofile='b/bsd/kern/X910WatchdogPolicy.inc'))
(ROOT/'ci-worktree/ci/x910-watchdog-policy.patch').write_bytes(patch.encode())
print('Generated opt-in watchdog policy; original executable unchanged; explicit flag 0 restores empty override')
