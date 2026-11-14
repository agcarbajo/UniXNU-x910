#!/usr/bin/env python3
"""Observe original driver service lookup and calendar time; no output changes."""
import argparse,json,subprocess
from pathlib import Path
from x910_prepare_iokit_observer import one

def service(text):
    decl='''
extern "C" int x910_boot_caller(uintptr_t);
extern "C" void x910_boot_io_event(uintptr_t, unsigned int, unsigned int);
'''
    marker='\nIOService *\nIOService::waitForService('
    text=one(text,marker,decl+marker);start=text.index('\nIOService::waitForService(');brace=text.index('\n{',start);end=text.index('\n}',brace)+2;body=text[brace:end]
    body=body[:2]+'''
    const uintptr_t x910_caller = (uintptr_t)__builtin_return_address(0);
    bool x910_watch = false;
    if (x910_boot_caller(x910_caller) && matching) {
        OSString *kind = OSDynamicCast(OSString, matching->getObject(gIOProviderClassKey));
        x910_watch = kind && kind->isEqualTo("IOAESAccelerator");
    }
    if (x910_watch) { x910_boot_io_event(x910_caller, 0, 0); }
'''+body[2:]
    body=one(body,'\treturn result;','\tif (x910_watch) { x910_boot_io_event(x910_caller, 9, result != nullptr); }\n\treturn result;')
    return text[:brace]+body+text[end:]

def clock(text):
    marker='\nvoid\nclock_get_calendar_microtime('
    text=one(text,marker,'\nextern void x910_boot_clock(uintptr_t, uint64_t);\n'+marker)
    return one(text,'\tclock_get_calendar_absolute_and_microtime(secs, microsecs, NULL);',
        '\tclock_get_calendar_absolute_and_microtime(secs, microsecs, NULL);\n\tif (secs) { x910_boot_clock((uintptr_t)__builtin_return_address(0), (uint64_t)*secs); }')

def main():
    p=argparse.ArgumentParser()
    for k in ('source-root','objects','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);report={}
    units=[('IOService.cpp','iokit/Kernel/IOService.cpp','iokit/DEVELOPMENT/IOService.cpo.json',service,'IOService.cpo'),('clock.c','osfmk/kern/clock.c','osfmk/DEVELOPMENT/clock.o.json',clock,'clock.o')]
    for name,path,dbfile,transform,obj in units:
        src=a.source_root/path;before=src.read_bytes();(a.out/(name+'.before')).write_bytes(before);out=a.out.resolve()/name;out.write_text(transform(before.decode()))
        db=json.JSONDecoder().raw_decode((a.objects/dbfile).read_text())[0];assert Path(db['file']).resolve()==src.resolve()
        argv=[str(out) if x==db['file'] else x for x in db['arguments']];argv[argv.index('-o')+1]=str(a.out.resolve()/obj);argv+=['-iquote',str(src.parent)]
        (a.out/(name+'.command.json')).write_text(json.dumps(argv,indent=2))
        with (a.out/(name+'.log')).open('w') as log:r=subprocess.run(argv,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT)
        assert before==src.read_bytes();report[name]={'compile_rc':r.returncode,'source_unchanged':True,'outputs_unchanged':True}
        if r.returncode:(a.out/'report.json').write_text(json.dumps(report,indent=2));raise SystemExit(r.returncode)
    (a.out/'report.json').write_text(json.dumps(report,indent=2));print('two copied dependency observers compiled; source and outputs preserved')
if __name__=='__main__':main()
