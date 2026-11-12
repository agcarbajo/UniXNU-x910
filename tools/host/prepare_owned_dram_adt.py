"""Create a distinct ADT requesting runtime binding to the loader allocation."""
from pathlib import Path
import hashlib
import json
import struct
import shutil
from make_x910_bootstrap_adt import node

ROOT=Path(__file__).resolve().parents[1]

def add_owned_dram(blob):
    offset=0;found=0
    def walk(parent):
        nonlocal offset,found
        count,children=struct.unpack_from('<II',blob,offset);offset+=8
        props=[]
        for _ in range(count):
            key,n=struct.unpack_from('<32sI',blob,offset);offset+=36
            key=key.split(b'\0')[0].decode('ascii')
            if offset+n>len(blob):raise ValueError('Truncated ADT')
            props.append((key,blob[offset:offset+n]));offset+=(n+3)&~3
        names=[value for key,value in props if key=='name']
        if len(names)!=1:raise ValueError('ADT must have one node name')
        name=names[0].rstrip(b'\0').decode('ascii')
        path='/' if parent is None else parent.rstrip('/')+'/'+name
        if name=='pram':raise ValueError('Existing panic region not supported')
        props=[p for p in props if p[0]!='name']
        if path=='/chosen':
            if any(k in ('dram-base','dram-size','darwinboot-owned-dram') for k,v in props):raise ValueError('Existing DRAM properties')
            props += [('dram-base',bytes(8)),('dram-size',bytes(8)),
                      ('darwinboot-owned-dram',struct.pack('<Q',1))]
            found+=1
        kids=[walk(path) for _ in range(children)]
        return node(name,props,kids)
    result=walk(None)
    if offset!=len(blob) or found!=1:raise ValueError('Require exactly one root chosen node')
    return result

def main():
    out=ROOT/'artifacts/xnu-owned-dram';out.mkdir(parents=True,exist_ok=True)
    source=ROOT/'artifacts/xnu-source-fixed'
    adt=(source/'kernel.macho.adt').read_bytes()
    if hashlib.sha256(adt).hexdigest()!='202fe4346acdf88307a26622bd69eb1f5744ad653513a23d83bdfbd1162ea792':raise ValueError('Reviewed ADT required')
    adt=add_owned_dram(adt)
    (out/'kernel.macho.adt').write_bytes(adt)
    shutil.copyfile(source/'kernel.macho',out/'kernel.macho')
    manifest=json.loads((source/'manifest.json').read_text())
    manifest.update(adt_sha256=hashlib.sha256(adt).hexdigest(),requires_loader_owned_dram=True,
                    owned_dram_placeholders=True,physical_tested=False)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'adt_sha256':manifest['adt_sha256'],'kernel_sha256':manifest['kernel_sha256']},indent=2))

if __name__=='__main__':main()
