#!/usr/bin/env python3
"""Fixed /product lookup availability only; no property values or identities."""
import argparse,json,re,subprocess
from pathlib import Path
from x910_prepare_iokit_observer import one

def instrument(text):
    declaration='\nextern "C" void x910_registry_event(unsigned int, unsigned int);\n'
    marker='\nIORegistryEntry::getProperty( const OSSymbol * aKey) const\n{'
    if text.count(marker)!=1:raise ValueError("getter source shape")
    text=declaration+text
    start=text.index(marker);brace=text.index('\n{',start);end=text.index('\n}',brace)+2
    body=text[brace:end]
    body=one(body,'\treturn obj;', '\tif (aKey && aKey->isEqualTo("product-id")) { x910_registry_event(2, obj != nullptr); }\n\treturn obj;')
    text=text[:brace]+body+text[end:]
    start=text.index('\nIORegistryEntry::fromPath(');brace=text.index('\n{',start);end=text.index('\n}',brace)+2
    body=text[brace:end];body=body[:2]+'\n\tconst bool x910_watch = path && !strcmp(path, "IODeviceTree:/product");'+body[2:]
    matches=re.findall(r'\breturn\s+([^;\n]+);',body)
    if len(matches)!=3:raise ValueError('fromPath return shape changed')
    body=re.sub(r'\breturn\s+([^;\n]+);', lambda m:'{ IORegistryEntry *x910_result = ('+m[1]+'); if (x910_watch) { x910_registry_event(1, x910_result != nullptr); } return x910_result; }',body)
    return text[:brace]+body+text[end:]

def main():
    p=argparse.ArgumentParser()
    for k in ('source','compile-db','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);before=a.source.read_bytes();(a.out/'IORegistryEntry.before.cpp').write_bytes(before)
    out=a.out.resolve()/'IORegistryEntry.cpp';out.write_text(instrument(before.decode()))
    db=json.JSONDecoder().raw_decode(a.compile_db.read_text())[0];assert Path(db['file']).resolve()==a.source.resolve()
    argv=[str(out) if x==db['file'] else x for x in db['arguments']];argv[argv.index('-o')+1]=str(a.out.resolve()/'IORegistryEntry.cpo');argv+=['-iquote',str(a.source.parent)]
    (a.out/'compile-command.json').write_text(json.dumps(argv,indent=2))
    with (a.out/'compile.log').open('w') as log:r=subprocess.run(argv,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT)
    assert before==a.source.read_bytes();(a.out/'report.json').write_text(json.dumps({'compile_rc':r.returncode,'source_unchanged':True,'property_values_read':False,'property_values_modified':False,'returns_modified':False,'scope':'first two original daemon IOKit initialization threads'},indent=2));print('registry availability copy compile rc',r.returncode);raise SystemExit(r.returncode)
if __name__=='__main__':main()
