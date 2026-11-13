#!/usr/bin/env python3
"""Own cache-copy experiment: advertise one raw MIG service after check-in.

Keep original binary, label, KeepAlive, credentials, all other jobs/services.
No data/crypto responses are supplied. Original clients decide how to handle
an unavailable service. Never apply the option to the XPC endpoint.
"""
import argparse,copy,importlib.util,json,os,plistlib,struct,sys,zlib
from pathlib import Path
from x910_package_iokit_helper import extend_trustcache
SERVICE='com.apple.fairplayd.versioned'
LABEL='com.apple.fairplayd.A2'

def change_cache(original):
    modified=copy.deepcopy(original)
    jobs=modified['LaunchDaemons']
    keys=[key for key,job in jobs.items() if job.get('Label')==LABEL]
    if len(keys)!=1:raise ValueError('one original FairPlay job required')
    job=jobs[keys[0]]
    if job.get('KeepAlive') is not True or job.get('Program')!='/usr/sbin/fairplayd.A2':raise ValueError('unexpected original job')
    services=job['MachServices']
    if services.get(SERVICE) is not True:raise ValueError('unexpected raw MIG declaration')
    services[SERVICE]={'HideUntilCheckIn':True,'ResetAtClose':True}
    verify=copy.deepcopy(modified)
    verify['LaunchDaemons'][keys[0]]['MachServices'][SERVICE]=True
    if verify!=original:raise ValueError('unrelated job changes')
    return modified

def replace_entries(raw,replacements):
    count,reserved,total=struct.unpack_from('<IIQ',raw,8)
    if raw[:8]!=b'NGPUADD2' or total!=len(raw):raise ValueError('addon format')
    at=24;chunks=[];seen=set()
    for _ in range(count):
        start=at;plen,mode,size,packed=struct.unpack_from('<IIQQ',raw,at);at+=24
        name=raw[at:at+plen-1].decode();names=raw[at:at+((plen+7)&~7)];at+=(plen+7)&~7
        at+=(packed+7)&~7
        if name in replacements:
            data=replacements[name];body=zlib.compress(data,9)
            chunks.append(struct.pack('<IIQQ',plen,mode,len(data),len(body))+names+body+bytes(-len(body)%8));seen.add(name)
        else:chunks.append(raw[start:at])
    if at!=len(raw) or seen!=set(replacements):raise ValueError('expected cache entries')
    body=b''.join(chunks)
    return b'NGPUADD2'+struct.pack('<IIQ',count,reserved,24+len(body))+body

def main():
    p=argparse.ArgumentParser()
    for name in ('addon','trust','out','unixnu'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    raw=a.addon.read_bytes();count=struct.unpack_from('<I',raw,8)[0];at=24;original=None
    for _ in range(count):
        plen,mode,size,packed=struct.unpack_from('<IIQQ',raw,at);at+=24
        name=raw[at:at+plen-1].decode();at+=(plen+7)&~7
        if name=='xpc/launchd.plist':original=zlib.decompress(raw[at:at+packed])
        at+=(packed+7)&~7
    if original is None:raise SystemExit('cache not found')
    source=plistlib.loads(original);target=change_cache(source)
    cache=a.out/'launchd.plist';cache.write_bytes(plistlib.dumps(target,fmt=plistlib.FMT_XML,sort_keys=False))
    import subprocess
    subprocess.run(['/usr/bin/plutil','-convert','binary1',str(cache)],check=True)
    assert plistlib.loads(cache.read_bytes())==target
    scripts=a.unixnu/'scripts';sys.path.insert(0,str(scripts))
    spec=importlib.util.spec_from_file_location('runtime',scripts/'build-boot-runtime.py');runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
    report=runtime.sign_launchd_cache(cache)
    changes={'xpc/launchd.plist':cache.read_bytes(),'xpc/launchd.plist.sig':cache.with_suffix('.plist.sig').read_bytes()}
    (a.out/'kernel.macho.gpuaddon').write_bytes(replace_entries(raw,changes))
    (a.out/'kernel.macho.trustcache').write_bytes(extend_trustcache(a.trust.read_bytes(),bytes.fromhex(report['cdhash'])))
    report.update({'changed_job':LABEL,'changed_raw_service':SERVICE,'all_other_configuration_preserved':True,'apple_executables_modified':False,'device_touched':False})
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('signed own cache variant: one raw service readiness policy; all other job fields preserved')
if __name__=='__main__':main()
