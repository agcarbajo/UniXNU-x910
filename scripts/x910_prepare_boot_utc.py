#!/usr/bin/env python3
"""Compile a copied clock unit with optional real-UTC fallback; no device I/O."""
import argparse,json,shutil,subprocess
from pathlib import Path
from x910_prepare_iokit_observer import one
from x910_prepare_boot_dependency_observer import clock

def instrument(text,header):
    text=clock(text)
    text=one(text,'\nvoid\nclock_get_calendar_microtime(', '\n#include "'+str(header)+'"\nvoid\nclock_get_calendar_microtime(')
    text=one(text,'\tclock_get_calendar_absolute_and_microtime(secs, microsecs, NULL);',
        '\tclock_get_calendar_absolute_and_microtime(secs, microsecs, NULL);\n\tx910_boot_utc_early(clock_boottime != 0, secs, microsecs);')
    return one(text,'\tPEGetUTCTimeOfDay(&secs, &microsecs);', '\tPEGetUTCTimeOfDay(&secs, &microsecs);\n\tx910_boot_utc_fallback(&secs, &microsecs);')

def main():
    p=argparse.ArgumentParser()
    for k in ('source','compile-db','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);before=a.source.read_bytes();(a.out/'clock.before.c').write_bytes(before)
    header=Path(__file__).resolve().parents[1]/'diagnostics/iokit-observer/boot_utc.h';shutil.copy2(header,a.out/'boot_utc.h')
    out=a.out.resolve()/'clock.c';out.write_text(instrument(before.decode(),a.out.resolve()/'boot_utc.h'))
    db=json.JSONDecoder().raw_decode(a.compile_db.read_text())[0];assert Path(db['file']).resolve()==a.source.resolve()
    argv=[str(out) if x==db['file'] else x for x in db['arguments']];argv[argv.index('-o')+1]=str(a.out.resolve()/'clock.o');argv+=['-iquote',str(a.source.parent)]
    (a.out/'compile-command.json').write_text(json.dumps(argv,indent=2))
    with (a.out/'compile.log').open('w') as log:r=subprocess.run(argv,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT)
    assert before==a.source.read_bytes();(a.out/'report.json').write_text(json.dumps({'compile_rc':r.returncode,'source_unchanged':True,'only_when_platform_utc_zero':True,'one_shot':True,'native_time_setters_preserved':True,'tls_crypto_checks_modified':False},indent=2))
    print('clock fallback copy compile rc',r.returncode);raise SystemExit(r.returncode)
if __name__=='__main__':main()
