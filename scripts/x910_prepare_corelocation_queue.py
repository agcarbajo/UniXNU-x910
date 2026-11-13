#!/usr/bin/env python3
"""Isolated CoreLocation scheduling experiment; original permissions retained.

Disable only automatic silo cohorts, using the original feature configuration
reader and serial-queue fallback. Never patch an Apple executable or system
image. A copied port kernel mounts one config over a read-only union only with
xclq=1. Restoring use28 removes that mount automatically.
"""
import argparse,copy,json,plistlib,shutil,struct,subprocess,zlib
from pathlib import Path
from x910_prepare_iokit_observer import one

def feature_flags(raw):
    before=plistlib.loads(raw);after=copy.deepcopy(before)
    if not isinstance(before,dict) or before.get('CLAutoCohort')!={'DevelopmentPhase':'FeatureComplete'}:
        raise ValueError('unexpected original AutoCohort schema')
    after['CLAutoCohort']['Enabled']=False
    fmt=plistlib.FMT_BINARY if raw.startswith(b'bplist00') else plistlib.FMT_XML
    return plistlib.dumps(after,fmt=fmt,sort_keys=False)

def overlay_source(text):
    return one(text,'\tnative_cryptex_os_view(p, scratch);','''
    /* Optional scheduling fallback. No authorization or location values change. */
    int x910_cl_independent = 0;
    PE_parse_boot_argn("xclq", &x910_cl_independent, sizeof(x910_cl_independent));
    if (x910_cl_independent == 1) {
        static const char source[] = "/private/var/ngpu/featureflags";
        static const char point[] = "/System/Library/FeatureFlags/Domain";
        static volatile int stage, status;
        native_gpu_addon_mount(p, scratch, 0x600, source, sizeof(source), point, sizeof(point),
            "/System/Library/FeatureFlags/Domain/Foundation.plist",
            "/System/Library/FeatureFlags/Domain/CoreLocation.plist", &stage, &status);
        printf("x910: CoreLocation independent queues mount stage %d status %d\\n", stage, status);
    }
\tnative_cryptex_os_view(p, scratch);''')

def append_flag(addon,flag):
    if addon[:8]!=b'NGPUADD2':raise ValueError('addon magic')
    n,reserved,total=struct.unpack_from('<IIQ',addon,8)
    if total!=len(addon):raise ValueError('addon size')
    at=24
    for _ in range(n):
        l,m,s,c=struct.unpack_from('<IIQQ',addon,at);at+=24
        name=addon[at:at+l-1].decode();at+=(l+7)&~7
        if name=='featureflags/CoreLocation.plist':raise ValueError('existing experiment flag')
        at+=(c+7)&~7
    if at!=len(addon):raise ValueError('addon records')
    name=b'featureflags/CoreLocation.plist\0';packed=zlib.compress(flag,9)
    record=struct.pack('<IIQQ',len(name),0o644,len(flag),len(packed))+name+bytes(-len(name)%8)+packed+bytes(-len(packed)%8)
    body=addon[24:]+record
    return b'NGPUADD2'+struct.pack('<IIQ',n+1,reserved,24+len(body))+body

def main():
    p=argparse.ArgumentParser()
    for key in ('source','compile-db','addon','original-flags','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    shutil.copy2(a.source,a.out/'kern_exec.before.c');shutil.copy2(a.original_flags,a.out/'CoreLocation.original.plist')
    candidate=a.out.resolve()/'kern_exec.c';candidate.write_text(overlay_source(a.source.read_text()))
    flags=feature_flags(a.original_flags.read_bytes());(a.out/'CoreLocation.plist').write_bytes(flags)
    (a.out/'kernel.macho.gpuaddon').write_bytes(append_flag(a.addon.read_bytes(),flags))
    config=json.JSONDecoder().raw_decode(a.compile_db.read_text())[0]
    assert Path(config['file']).resolve()==a.source.resolve()
    argv=[str(candidate) if x==config['file'] else x for x in config['arguments']]
    argv[argv.index('-o')+1]=str(a.out.resolve()/'kern_exec.o');argv+=['-iquote',str(a.source.parent)]
    (a.out/'compile-command.json').write_text(json.dumps(argv,indent=2))
    with (a.out/'compile.log').open('w') as log:r=subprocess.run(argv,cwd=config['directory'],stdout=log,stderr=subprocess.STDOUT)
    assert a.source.read_bytes()==(a.out/'kern_exec.before.c').read_bytes()
    (a.out/'report.json').write_text(json.dumps({'compile_rc':r.returncode,'source_unchanged':True,'apple_executables_modified':False,'authorization_changes':False,'only_flag':'CoreLocation/CLAutoCohort.Enabled=false','boot_gate':'xclq=1'},indent=2))
    print('CoreLocation config-copy and gated port mount: compile rc',r.returncode)
    raise SystemExit(r.returncode)
if __name__=='__main__':main()
