#!/usr/bin/env python3
"""Stage an isolated XNU 10063 Linux build, retaining all files in the project."""
import concurrent.futures
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'artifacts/xnu-linux'
TREE = OUT/'tree'


def fetch(entry):
    name,url,commit=entry
    destination=TREE/'refer'/name
    with (OUT/('fetch-'+name+'.log')).open('ab') as log:
        def call(*args): subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,check=True)
        if not (destination/'.git').exists():
            destination.mkdir(parents=True,exist_ok=True)
            call('git','init',str(destination))
            call('git','-C',str(destination),'remote','add','origin',url)
            call('git','-C',str(destination),'fetch','--depth','1','origin',commit)
            call('git','-C',str(destination),'checkout','--detach','FETCH_HEAD')
        actual=subprocess.check_output(['git','-C',str(destination),'rev-parse','HEAD'],text=True).strip()
        if actual!=commit: raise RuntimeError(name+' revision mismatch')
    return {'name':name,'url':url,'commit':commit}


def main():
    if ' ' in str(ROOT): raise SystemExit('Use /mnt/x910-ipados bind mount')
    for name in ('scripts','refer','.cache','drivers','kits'):
        (TREE/name).mkdir(parents=True,exist_ok=True)
    # Normalize shell line endings without modifying the reference checkout.
    for file in (ROOT/'sources/UniXNU/scripts').rglob('*'):
        if file.is_file() and '__pycache__' not in file.parts:
            target=TREE/'scripts'/file.relative_to(ROOT/'sources/UniXNU/scripts')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
            target.chmod(0o755)
    for target,source in [('patches',ROOT/'sources/UniXNU/patches'),
                          ('kits/NativePrelink',ROOT/'sources/UniXNU/kits/NativePrelink'),
                          ('drivers/ArmCpu',ROOT/'sources/UniXNU/drivers/ArmCpu'),
                          ('drivers/ArmDTPlatform',ROOT/'sources/UniXNU/drivers/ArmDTPlatform'),
                          ('refer/xnu',OUT/'xnu-original')]:
        link=TREE/target
        if not link.exists(): link.symlink_to(source,target_is_directory=True)
    work=TREE/'.cache/xnu-work'
    if not (work/'.git').exists():
        subprocess.run(['git','clone','--shared',str(OUT/'xnu-original'),str(work)],check=True)
    entries=[
        ('AvailabilityVersions','https://github.com/apple-oss-distributions/AvailabilityVersions.git','933f9360f1b70dfbda5548386a3d65e0358b4f7d'),
        ('libdispatch','https://github.com/apple-oss-distributions/libdispatch.git','30fe6a7d945340ce69cef121132f049e810089a5'),
        ('libplatform','https://github.com/apple-oss-distributions/libplatform.git','a00a4cc36da2110578bcf3b8eeeeb93dcc7f4e11'),
        ('libpthread','https://github.com/apple-oss-distributions/libpthread.git','c0e60fb5ecfc54cf379c261d3f9572cc22ded891'),
        ('bootstrap_cmds','https://github.com/markmentovai/bootstrap_cmds.git','f337e600741638896fb6056ce87c6479f74b89a3'),
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        records=list(pool.map(fetch,entries))
    (OUT/'linux-sources.json').write_text(json.dumps(records,indent=2)+'\n')
    print('Sources staged: '+str(TREE))


if __name__=='__main__': main()
