#!/usr/bin/env python3
"""Mark two original daemon exec lifetimes; trace numbers/statuses, never args."""
import argparse,json,subprocess
from pathlib import Path
from x910_prepare_iokit_observer import one
from x910_prepare_corelocation_queue import overlay_source

def instrument_exec(text):
    text=one(text,'\nvoid\nset_proc_name(struct image_params *imgp, proc_t p)',
        '\nextern void x910_pre_arm(unsigned int);\nvoid\nset_proc_name(struct image_params *imgp, proc_t p)')
    text=one(text,"\tp->p_comm[buflen] = '\\0';", "\tp->p_comm[buflen] = '\\0';\n\tif (!strcmp(p->p_comm, \"fairplayd.A2\")) { x910_pre_arm((unsigned int)proc_pid(p)); }")
    return text

def main():
    p=argparse.ArgumentParser()
    for key in ('source','compile-db','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);before=a.source.read_bytes();(a.out/'kern_exec.before.c').write_bytes(before)
    out=a.out.resolve()/'kern_exec.c';out.write_text(overlay_source(instrument_exec(before.decode())))
    db=json.JSONDecoder().raw_decode(a.compile_db.read_text())[0];assert Path(db['file']).resolve()==a.source.resolve()
    argv=[str(out) if x==db['file'] else x for x in db['arguments']];argv[argv.index('-o')+1]=str(a.out.resolve()/'kern_exec.o');argv+=['-iquote',str(a.source.parent)]
    (a.out/'compile-command.json').write_text(json.dumps(argv,indent=2))
    with (a.out/'compile.log').open('w') as log:r=subprocess.run(argv,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT)
    assert before==a.source.read_bytes();(a.out/'report.json').write_text(json.dumps({'compile_rc':r.returncode,'source_unchanged':True,'exec_return_unmodified':True,'device_identity_or_arguments_logged':False,'first_daemon_lifetimes':2},indent=2));print('preinit marker copied unit compile rc',r.returncode);raise SystemExit(r.returncode)
if __name__=='__main__':main()
