#!/usr/bin/env python3
"""Apply the pinned UniXNU patches and isolated Linux host compatibility edits."""
from pathlib import Path
import hashlib
import os
import subprocess

ROOT=Path(__file__).resolve().parents[1]
TREE=ROOT/'artifacts/xnu-linux/tree'
WORK=TREE/'.cache/xnu-work'


def main():
    # Apply unmodified generic UniXNU patch files in the same order as its builder.
    files=sorted((ROOT/'sources/UniXNU/patches/xnu').glob('*.patch'))+sorted((ROOT/'sources/UniXNU/kits/NativePrelink/patches').glob('*.patch'))
    cache=TREE/'.cache/normalized-patches';cache.mkdir(exist_ok=True)
    identity=hashlib.sha256(b''.join(p.name.encode()+p.read_bytes() for p in files)).hexdigest()
    stamp=cache/'applied.sha256'
    if stamp.exists() and stamp.read_text()!=identity:
        raise RuntimeError('The source patch set changed; review before rebuilding')
    if not stamp.exists():
        # These later hooks overlap earlier root patches, as documented by
        # the upstream build-xnu-4k-baseline.sh reverse/reapply sequence.
        for name in ('zzz-boot-progress.patch','zzy-staged-system-apps.patch','zzy-native-gpu-addon-mount.patch'):
            patch=ROOT/'sources/UniXNU/patches/xnu'/name
            if subprocess.run(['git','-C',str(WORK),'apply','--reverse','--check',str(patch)],capture_output=True).returncode==0:
                subprocess.run(['git','-C',str(WORK),'apply','--reverse',str(patch)],check=True)
    for index,patch in enumerate(files):
        normalized=cache/f'{index:03d}-{patch.name}'
        normalized.write_bytes(patch.read_bytes().replace(b'\r\n',b'\n'))
        if stamp.exists(): continue
        check=subprocess.run(['git','-C',str(WORK),'apply','--reverse','--check',str(normalized)],capture_output=True)
        if check.returncode:
            result=subprocess.run(['git','-C',str(WORK),'apply',str(normalized)],capture_output=True)
            if result.returncode:raise RuntimeError(patch.name+': '+result.stderr.decode())
    stamp.write_text(identity)
    for name in ('Makefile','makedefs/MakeInc.cmd','makedefs/MakeInc.top','SETUP/config/doconf'):
        path=WORK/name;s=path.read_text()
        if name=='Makefile':
            s=s.replace('/usr/sbin/sysctl -n hw.physicalcpu','nproc').replace('/usr/sbin/sysctl -n hw.logicalcpu','nproc')
        elif name.endswith('doconf'):
            s=s.replace('#!/bin/csh -f','#!/usr/bin/env -S csh -f')
        elif name.endswith('MakeInc.top'):
            s=s.replace('$(shell /usr/sbin/sysctl -n hw.memsize)',str(os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')))
        else:
            s=s.replace('/usr/bin/xcrun','xcrun').replace('PLUTIL = /usr/bin/plutil','PLUTIL = plutil')
        path.write_text(s)
    print(f'{len(files)} UniXNU patches and Linux host makefile adjustments applied')


if __name__=='__main__':main()
