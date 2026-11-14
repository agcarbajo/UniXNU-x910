#!/usr/bin/env python3
"""Observe numeric AES adapter results in a copied port unit. No arguments read."""
import argparse,json,re,shutil,subprocess
from pathlib import Path
from x910_prepare_iokit_observer import one
DECL='''
extern void x910_crypto_event(unsigned int, unsigned int);
static int x910_crypto_result(unsigned int operation, int result) {
    x910_crypto_event(operation, (unsigned int)result);
    return result;
}
'''
def instrument(text):
    for name,op,count in [('aes_decrypt_key',1,1),('aes_decrypt_cbc',2,2)]:
        match=re.search(r'\n'+name+r'\(',text)
        if not match:raise ValueError('function missing')
        start=text.index('\n{',match.start());end=text.index('\n}',start)+2
        body=text[start:end]
        returns=re.findall(r'\breturn\s+([^;]+);',body)
        if len(returns)!=count:raise ValueError('return shape changed')
        body=re.sub(r'\breturn\s+([^;]+);',lambda m:f'return x910_crypto_result({op}, {m[1]});',body)
        text=text[:start]+body+text[end:]
    return DECL+text

def main():
    p=argparse.ArgumentParser()
    for k in ('source','compile-db','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);before=a.source.read_bytes()
    (a.out/'corecrypto_aes.before.c').write_bytes(before);out=a.out.resolve()/'corecrypto_aes.c';out.write_text(instrument(before.decode()))
    db=json.JSONDecoder().raw_decode(a.compile_db.read_text())[0];assert Path(db['file']).resolve()==a.source.resolve()
    argv=[str(out) if x==db['file'] else x for x in db['arguments']];argv[argv.index('-o')+1]=str(a.out.resolve()/'corecrypto_aes.o');argv+=['-iquote',str(a.source.parent)]
    (a.out/'compile-command.json').write_text(json.dumps(argv,indent=2))
    with (a.out/'compile.log').open('w') as log:r=subprocess.run(argv,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT)
    assert before==a.source.read_bytes();(a.out/'report.json').write_text(json.dumps({'compile_rc':r.returncode,'original_unchanged':True,'arguments_logged':False,'returns_modified':False,'scope':'callback gated to original daemon selector21 thread'},indent=2))
    print('copied AES adapters: compile rc',r.returncode);raise SystemExit(r.returncode)
if __name__=='__main__':main()
