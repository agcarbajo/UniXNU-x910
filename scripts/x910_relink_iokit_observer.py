#!/usr/bin/env python3
"""Isolated incremental relink, gated by exact baseline except LC_UUID.

Read existing object lists and archives; write only a fresh output directory.
Does not prelink, seal, flash or boot. Object identity is checked by caller's
translation-unit compile; all other link inputs remain the baseline inputs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import os
import shlex
import struct
import subprocess


def normalized(data):
    b = bytearray(data)
    if struct.unpack_from('<I', b)[0] != 0xfeedfacf:
        raise ValueError('not Mach-O')
    offset = 32
    uuid_count = 0
    for _ in range(struct.unpack_from('<I', b, 16)[0]):
        cmd, size = struct.unpack_from('<II', b, offset)
        if cmd == 0x1b:
            if size != 24:
                raise ValueError('unexpected LC_UUID')
            b[offset+8:offset+24] = bytes(16)
            uuid_count += 1
        offset += size
    if uuid_count != 1:
        raise ValueError('expected one LC_UUID')
    return bytes(b)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--objects', type=Path, required=True)
    p.add_argument('--replacement', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--extra-replacement', action='append', default=[], metavar='OBJECT_SUFFIX=FILE')
    p.add_argument('--additional-object', action='append', default=[], type=Path, help='Owned relocatable objects, candidate link only')
    a = p.parse_args()
    if any(not item.is_file() or item.suffix not in ('.o','.cpo') for item in a.additional_object):
        raise SystemExit('invalid additional object')
    if a.out.exists():
        raise SystemExit('output must be new')
    a.out.mkdir(parents=True)
    flags = shlex.split((a.objects/'.LDFLAGS').read_text().strip('\0\n'))
    flags.remove('-lcc_kext')
    # Read the source version from the original Mach-O rather than guessing it.
    original = a.objects/'mach.development.bcm2837.unstripped.noctf'
    raw = original.read_bytes()
    offset = 32
    version = None
    for _ in range(struct.unpack_from('<I', raw, 16)[0]):
        cmd, size = struct.unpack_from('<II', raw, offset)
        if cmd == 0x2a:
            v = struct.unpack_from('<Q', raw, offset+8)[0]
            version = '.'.join(map(str, [v>>40, (v>>30)&1023, (v>>20)&1023, (v>>10)&1023, v&1023]))
        offset += size
    if not version:
        raise SystemExit('missing source version')
    flags += ['-Wl,-source_version,'+version]
    archives = shlex.split((a.objects/'mach.development.bcm2837.link/mach.development.bcm2837.linkarchives').read_text())
    filelist = (a.objects/'link.filelist').read_text()
    entries = filelist.splitlines()
    matches = [x for x in entries if x.endswith('/iokit/DEVELOPMENT/IOUserClient.cpo')]
    if len(matches) != 1:
        raise SystemExit('expected exactly one IOUserClient object')
    report = {'baseline_equivalent_except_uuid': False, 'candidate_link_rc': None,
              'tablet_contacted': False, 'baseline_objects_modified': False}
    for label in ('baseline', 'candidate'):
        if label == 'candidate':
            filelist = filelist.replace(matches[0], str(a.replacement.resolve()))
            for spec in a.extra_replacement:
                suffix, target = spec.split('=',1)
                selected = [x for x in entries if x.endswith('/'+suffix)]
                if len(selected) != 1 or not Path(target).is_file():
                    raise SystemExit('invalid extra object replacement')
                filelist = filelist.replace(selected[0],str(Path(target).resolve()))
            if a.additional_object:
                filelist = filelist.rstrip('\n') + '\n' + ''.join(str(item.resolve())+'\n' for item in a.additional_object)
        listing = a.out.resolve()/(label+'.filelist')
        listing.write_text(filelist)
        argv = flags + ['-filelist', str(listing)]
        argv += [str(a.objects.resolve()/x) for x in ('lastkerneldataconst.o','lastkernelconstructor.o','nonlto.o','version.o')]
        output = a.out.resolve()/(label+'.unsealed.macho')
        argv += ['-o', str(output), '-lcc_kext'] + archives
        (a.out/(label+'-command.json')).write_text(json.dumps(argv,indent=2))
        env = dict(os.environ, DEVELOPER_DIR='/Applications/Xcode_26.6.app/Contents/Developer')
        with (a.out/(label+'.log')).open('w') as log:
            rc = subprocess.run(argv, cwd=a.objects, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        if rc:
            raise SystemExit(f'{label} link failed: {rc}')
        if label == 'baseline':
            report['baseline_equivalent_except_uuid'] = normalized(output.read_bytes()) == normalized(raw)
            if not report['baseline_equivalent_except_uuid']:
                raise SystemExit('baseline mismatch; candidate not linked')
        else:
            report['candidate_link_rc'] = rc
            report['candidate_sha256'] = hashlib.sha256(output.read_bytes()).hexdigest()
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__ == '__main__':
    main()
