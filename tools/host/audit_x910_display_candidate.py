"""Recheck display aliases against the final locally prelinked X910 candidate."""
from pathlib import Path
import argparse,hashlib,json,struct,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho,backed_offset
parser=argparse.ArgumentParser();parser.add_argument('candidate',type=Path);parser.add_argument('--ci-artifact',type=Path,required=True)
parser.add_argument('--after-data',action='store_true')
args=parser.parse_args();candidate=args.candidate;kernel=candidate/'kernel.macho';blob=kernel.read_bytes();image=macho(blob)
plan=json.loads((candidate/'kernel.json').read_text())
report=json.loads((args.ci_artifact/'component-reports/native-legacy-display/build-report.json').read_text())
abi=json.loads((ROOT/'ci-worktree/ci/x910-display-abi.json').read_text())
names={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm-22','--defined-only',kernel],text=True).splitlines() if len(p:=line.split())==3}
def require(c,why):
    if not c:raise RuntimeError(why)
require(report['virtual_entries']==358 and not report['original_instructions_modified'],'Qualified display build')
require(not report['xiaomi_hardware_probes'] and not report['client_vptr_interception'],'X910 integration scope')
require(report['abi_sha256']==hashlib.sha256((ROOT/'ci-worktree/ci/x910-display-abi.json').read_bytes()).hexdigest(),'Local ABI record matches compile input')
for name,value in report['bindings'].items():require(names.get(name)==int(value,16),'Final alias '+name)
for name in ('_native_legacy_display_probe','_native_legacy_display_late_probe','_native_legacy_display_checkpoint',
             '__ZTV19NativeLegacyDisplay','__GLOBAL__sub_I_NativeLegacyDisplay.cpp','__GLOBAL__sub_I_NativeGOPPresenter.cpp'):
    require(name in names,'Linked display lifecycle '+name)
family='com.apple.iokit.IOMobileGraphicsFamily'
require(plan['original_executable_sha256'][family]==abi['family_text_sha256'],'Pinned original family')
checked={}
for module,digest in plan['original_executable_sha256'].items():
    extent=next(e for e in plan['extents'] if e['module']==module and e['segment']=='__TEXT_EXEC')
    offset=backed_offset(image['segments'],extent['va'],extent['size'],len(blob))
    actual=hashlib.sha256(blob[offset:offset+extent['size']]).hexdigest()
    require(actual==digest,'Unchanged original executable '+module);checked[module]=actual
policy=json.loads((candidate/'kernel.policy.json').read_text())
require(policy['kernel_sha256']==hashlib.sha256(blob).hexdigest() and policy['policy_count']==2,'Filled owner policies')
hook_call=None
if args.after_data:
    start=names['_load_init_program'];end=min(v for v in names.values() if v>start)
    offset=backed_offset(image['segments'],start,end-start,len(blob))
    body=blob[offset:offset+end-start];target=names['_x910_display_after_data'];calls=[]
    for at in range(0,len(body)-3,4):
        w=struct.unpack_from('<I',body,at)[0]
        if w&0xfc000000!=0x94000000:continue
        delta=w&0x3ffffff
        if delta&(1<<25):delta-=1<<26
        if start+at+delta*4==target:calls.append(start+at)
    require(len(calls)==1,'Unique compiled pre-launch Data/display hook')
    hook_call=hex(calls[0])
result=dict(passed=True,kernel_sha256=policy['kernel_sha256'],alias_count=len(report['bindings']),
    virtual_entries=358,checked_original_executables=checked,physical_tablet=False,display_presented=False)
result['after_data_hook_call']=hook_call
(candidate/'display-bindings-recheck.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS: final display aliases, lifecycle, owner policies and all original executable hashes')
