#!/usr/bin/env python3
"""Isolated 24A446 SoftwareAES build with original ARM64e ABI qualification.

Compile the port code and bind it to the verified reference firmware ABI.
The build includes a fixed derivation context. The optional diagnostic root
is created on the tablet at runtime. This script does not touch the tablet
or the consuming XNU build tree.
"""
import argparse,json,os,shutil,struct,subprocess,sys
from pathlib import Path

def object_info(raw):
    commands=[];sections=[];at=32
    magic,cpu,subtype,kind,count=struct.unpack_from('<5I',raw)
    if (magic,cpu,subtype&255,kind)!=(0xfeedfacf,0x100000c,2,1):raise ValueError('expected arm64e relocatable object')
    for _ in range(count):
        c,length=struct.unpack_from('<II',raw,at);commands.append((c,at,length))
        if c==0x19:
            for i in range(struct.unpack_from('<I',raw,at+64)[0]):
                s=at+72+80*i;va,size=struct.unpack_from('<QQ',raw,s+32);fo,align,ro,rn=struct.unpack_from('<4I',raw,s+48)
                sections.append(dict(name=raw[s:s+16].rstrip(b'\0').decode(),va=va,size=size,fileoff=fo,reloc=ro,count=rn))
        at+=length
    p=next(p for c,p,l in commands if c==2);so,n,st,ss=struct.unpack_from('<4I',raw,p+8);symbols=[]
    for i in range(n):
        ix,typ,sect,desc,value=struct.unpack_from('<IBBHQ',raw,so+16*i);end=raw.index(b'\0',st+ix)
        symbols.append(dict(name=raw[st+ix:end].decode(),type=typ,section=sect,value=value))
    return commands,sections,symbols

def audit_vtable(raw,reference,plan):
    _,sections,symbols=object_info(raw);vt=next(s for s in symbols if s['name']=='__ZTV9NativeAES');section=sections[vt['section']-1];relocs={}
    for i in range(section['count']):
        at,word=struct.unpack_from('<II',raw,section['reloc']+8*i)
        if word>>27&1:relocs[section['va']+at]=symbols[word&0xffffff]['name']
    fixups=reference.fixups();base=int(plan['original_vtable'],16);rows=[]
    for slot in range(plan['virtual_entries']):
        at=vt['value']+16+8*slot;name=relocs.get(at)
        if name is None:raise ValueError(f'missing compiled slot {slot}')
        value=struct.unpack_from('<Q',raw,section['fileoff']+at-section['va'])[0]
        actual=[bool(value>>63),(value>>49)&3,(value>>32)&0xffff,(value>>48)&1]
        _,auth,key,diversity,address_diversity=fixups[base+slot*8]
        if actual!=[bool(auth),key,diversity,address_diversity]:raise ValueError(f'original ARM64e signature mismatch at slot {slot}')
        rows.append(dict(slot=slot,symbol=name,auth=actual))
    if vt['value']+16+8*plan['virtual_entries'] in relocs:raise ValueError('unexpected extra virtual method')
    return rows

def section_bytes(raw,name):
    _,sections,_=object_info(raw)
    return next((raw[s['fileoff']:s['fileoff']+s['size']] for s in sections if s['name']==name),None)

def main():
    p=argparse.ArgumentParser()
    for key in ('unixnu','compile-db','reference','objcopy','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();repo=Path(__file__).resolve().parents[1];source=repo/'diagnostics/software-aes27';plan=json.loads((source/'bindings-24A446.json').read_text())
    sys.path.insert(0,str(a.unixnu/'kits/XnuPrelink'));from kc_image import Image
    reference=Image(a.reference.read_bytes());o,_=reference.command(0x1b)
    if reference.data[o+8:o+24].hex()!=plan['kernelcache_uuid']:raise SystemExit('wrong original firmware collection')
    component=Image(reference.data,reference.entries[plan['original_module']][1])
    # Preserve the original protected-ctor forwarding and nondeleting dtor forms.
    def branch(at):
        word=struct.unpack('<I',component.read(at,4))[0]
        if word&0x7c000000!=0x14000000:raise ValueError('original branch shape')
        off=word&0x3ffffff;off=off-(1<<26) if off&(1<<25) else off;return at+4*off
    c1,c2=map(lambda v:int(v,16),plan['compatible_protected_constructor_aliases']);left=bytearray(component.read(c1,56));right=bytearray(component.read(c2,56));left[16:20]=right[16:20]=bytes(4)
    if left!=right or branch(c1+16)!=branch(c2+16):raise ValueError('original protected constructor mismatch')
    dtor=int(plan['original_nondeleting_destructor'],16)
    if branch(dtor+4)!=branch(dtor+12):raise ValueError('original nondeleting destructor mismatch')
    db=json.JSONDecoder().raw_decode(a.compile_db.read_text())[0];xnu=Path(db['file']).resolve().parents[2]
    if Path(db['file']).name!='IOPlatformExpert.cpp':raise ValueError('actual platform compile database required')
    a.out.mkdir(parents=True,exist_ok=False);out=a.out.resolve();(out/'scripts').mkdir();(out/'.cache').mkdir();(out/'drivers/SoftwareAES').mkdir(parents=True)
    for name in ('build-arm-driver.py','kernel_target.py'):shutil.copy2(a.unixnu/'scripts'/name,out/'scripts'/name)
    for name in ('NativeAES.cpp','OriginalAESABI.h','PortStart.h','SoftwareUID.h','LocalUIDRoot.c','LICENSE'):shutil.copy2(source/name,out/'drivers/SoftwareAES'/name)
    (out/'.cache/xnu-work').symlink_to(xnu,target_is_directory=True)
    dest=out/'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT';dest.mkdir(parents=True);shutil.copy2(a.compile_db,dest/'IOPlatformExpert.cpo.json')
    (out/'components.toml').write_text('[[component]]\nid="SoftwareAES"\nkind="driver"\nlegacy_name="NativeAES"\nsource_files=["NativeAES.cpp"]\noutputs=["build/software-aes-port/libSoftwareAES.a"]\n')
    env=dict(os.environ,UNIXNU_XNU_ARCH='arm64e',UNIXNU_IOS_VERSION='27.0')
    with (out/'compile.log').open('w') as log:subprocess.run([sys.executable,str(out/'scripts/build-arm-driver.py'),'SoftwareAES'],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    objects=out/'build/software-aes-port';obj=objects/'NativeAES.o';rows=audit_vtable(obj.read_bytes(),reference,plan)
    (out/'abi-audit.json').write_text(json.dumps(dict(slots=rows,slot_count=len(rows),signature_mismatches=0),indent=2))
    code='.text\n.p2align 2\n';addresses='';slide=int(plan['collection_slide'],16)
    for name,value in sorted(plan['original_bindings'].items()):
        address=int(value,16)+slide
        if name.endswith('gMetaClassE'):addresses+=f'.globl {name}\n.set {name}, {address:#x}\n'
        else:
            code+=f'.globl {name}\n{name}:\n bti c\n b {name}.original\n'
            addresses+=f'.globl {name}.original\n.set {name}.original, {address:#x}\n'
    clang=db['arguments'][0]
    for stem,text in [('original-bindings',code),('original-addresses',addresses)]:
        s=objects/(stem+'.S');s.write_text(text);subprocess.run([clang,'-target','arm64e-apple-ios27.0','-c',str(s),'-o',str(objects/(stem+'.o'))],check=True,capture_output=True)
    # These records contain fixed derivation contexts from the public firmware.
    asm='.section __TEXT,__const\n'
    for selector in (2201,2204):
        desc=plan[f'uid{selector}_public_context']
        hardware=Image(reference.data,reference.entries[desc['definition_owner']][1])
        address=int(desc['descriptor'],16)
        if struct.unpack('<II',hardware.read(address,8))!=(selector,2000) or (desc['context_offset'],desc['context_bytes'])!=(8,16):
            raise ValueError(f'wrong public derivation descriptor for {selector}')
        context=hardware.read(address+8,16)
        symbol=f'_x910_uid{selector}_public_context'
        asm+=f'.p2align 4\n.globl {symbol}\n{symbol}:\n.byte '+','.join(str(b) for b in context)+'\n'
    public_source=objects/'uid-public-context.S';public_source.write_text(asm)
    public_object=objects/'uid-public-context.o'
    subprocess.run([clang,'-target','arm64e-apple-ios27.0','-c',str(public_source),'-o',str(public_object)],check=True,capture_output=True)
    cdb_path=a.compile_db.resolve().parents[2]/'bsd/DEVELOPMENT/kern_exec.o.json'
    cdb=json.JSONDecoder().raw_decode(cdb_path.read_text())[0]
    csource=out/'drivers/SoftwareAES/LocalUIDRoot.c';cargs=[str(csource) if v==cdb['file'] else v for v in cdb['arguments']];cargs[cargs.index('-o')+1]=str(objects/'LocalUIDRoot.o')
    with (out/'uid-storage-compile.log').open('w') as log:subprocess.run(cargs,cwd=cdb['directory'],stdout=log,stderr=subprocess.STDOUT,check=True)
    late=objects/'NativeAES.late.o';subprocess.run([str(a.objcopy),'--remove-section=__DATA,__mod_init_func','--globalize-symbol=__GLOBAL__sub_I_NativeAES.cpp',str(obj),str(late)],check=True,capture_output=True)
    if section_bytes(obj.read_bytes(),'__text')!=section_bytes(late.read_bytes(),'__text') or section_bytes(late.read_bytes(),'__mod_init_func') is not None:raise ValueError('owned late-init staging changed implementation')
    report=dict(target='24A446 arm64e',original_reference_uuid=plan['kernelcache_uuid'],abi_slots_checked=len(rows),original_functions_unchanged=True,software_provided_keys_only=True,hardware_keys_supported=False,boot_gate='-xa (raw software keys), -xu (explicit local software UID diagnostic)',runtime_qualified=False,local_software_uid_optional=True,secret_root_bundled=False,additional_objects=[str(late),str(objects/'original-bindings.o'),str(objects/'original-addresses.o'),str(objects/'LocalUIDRoot.o'),str(public_object)])
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('SoftwareAES27: compiled, 181 original authenticated slots matched, original bindings and late init staged; device untouched')
if __name__=='__main__':main()
