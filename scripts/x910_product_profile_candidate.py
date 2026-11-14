#!/usr/bin/env python3
"""Copy one NON-UNIQUE model property from the matching public firmware DT.

No device provisioning, serials, keys, certificates or licenses are copied.
Only an isolated diagnostic ADT is written. Original image/code/checks remain.
"""
import argparse,json,plistlib,struct
from pathlib import Path

MAX_SIZE=16*1024*1024
MODEL=b'iPad17,3'

def parse_dt(raw):
    if not 8<=len(raw)<=MAX_SIZE:raise ValueError('ADT size')
    nodes={};visited=0
    def node(at,parent,depth=0):
        nonlocal visited
        if depth>64 or visited>=8192 or at+8>len(raw):raise ValueError('ADT nesting')
        visited+=1;start=at;count,children=struct.unpack_from('<II',raw,at);at+=8
        if count>4096 or children>4096:raise ValueError('ADT counts')
        properties={}
        for _ in range(count):
            if at+36>len(raw):raise ValueError('property header')
            name,size=struct.unpack_from('<32sI',raw,at);at+=36;length=size&0x7fffffff
            if at+((length+3)&~3)>len(raw):raise ValueError('property length')
            key=name.rstrip(b'\0').decode('ascii')
            if key in properties:raise ValueError('duplicate property')
            properties[key]={'raw_length':size,'value':raw[at:at+length]};at+=(length+3)&~3
        name=properties.get('name',{}).get('value',b'').rstrip(b'\0').decode('ascii')
        path='/' if depth==0 else parent.rstrip('/')+'/'+name
        if path in nodes:raise ValueError('duplicate node path')
        nodes[path]={'at':start,'properties_end':at,'property_count':count,'properties':properties}
        for _ in range(children):at=node(at,path,depth+1)
        return at
    end=node(0,'')
    if any(raw[end:]):raise ValueError('non-padding tail')
    return nodes

def validate_manifest(manifest):
    if manifest.get('ProductBuildVersion')!='24A446' or MODEL.decode() not in manifest.get('SupportedProductTypes',[]):raise ValueError('firmware build/profile mismatch')
    matches=[]
    for entry in manifest.get('BuildIdentities',[]):
        info=entry.get('Info',{});path=entry.get('Manifest',{}).get('DeviceTree',{}).get('Info',{}).get('Path','')
        if info.get('DeviceClass')=='j820ap' and entry.get('Ap,ProductType')==MODEL.decode() and path=='Firmware/all_flash/DeviceTree.j820ap.im4p':matches.append(entry)
    if not matches:raise ValueError('no matching public DeviceTree identity')

def candidate(current,firmware):
    old=parse_dt(current);public=parse_dt(firmware)
    for tree in (old,public):
        if tree['/']['properties'].get('model',{}).get('value',b'').rstrip(b'\0')!=MODEL:raise ValueError('DT model mismatch')
    identifiers=[entry['value'].rstrip(b'\0') for n in old.values() for key,entry in n['properties'].items() if key in ('serial-number','mlb-serial-number')]
    if len(identifiers)!=2 or any(v!=b'X910-LOCAL' for v in identifiers):raise ValueError('diagnostic local identity required')
    target=old.get('/product');source=public.get('/product',{}).get('properties',{}).get('product-id')
    if not target or 'product-id' in target['properties']:raise ValueError('missing or already configured target product node')
    if not source or len(source['value'])!=20:raise ValueError('unexpected public product property')
    addition=struct.pack('<32sI',b'product-id',source['raw_length'])+source['value']
    pos=target['properties_end'];header=target['at'];out=bytearray(current[:pos]+addition+current[pos:])
    struct.pack_into('<I',out,header,target['property_count']+1)
    recovered=bytearray(out[:pos]+out[pos+len(addition):]);struct.pack_into('<I',recovered,header,target['property_count'])
    if bytes(recovered)!=current:raise ValueError('unrelated byte changes')
    parsed=parse_dt(out)
    if parsed['/product']['properties']['product-id']!=source:raise ValueError('new property did not round-trip')
    return bytes(out)

def main():
    p=argparse.ArgumentParser()
    for key in ('adt','firmware-dt','manifest','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();validate_manifest(plistlib.loads(a.manifest.read_bytes()))
    original=a.adt.read_bytes();result=candidate(original,a.firmware_dt.read_bytes());a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'kernel.macho.adt').write_bytes(result)
    report={'source_build':'24A446','source_model':'iPad17,3/j820ap','changed_property':'/product/product-id','property_bytes':20,'value_recorded':False,'unrelated_bytes_preserved':True,'local_unique_identity_preserved':True,'apple_executables_modified':False,'cryptographic_checks_modified':False,'device_touched':False}
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('isolated public model-property candidate; unrelated ADT bytes and X910-LOCAL retained')
if __name__=='__main__':main()
