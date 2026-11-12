#!/usr/bin/env python3
"""Record upstream provenance and actual byte comparisons for gts9wifi."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    reference = ROOT/'sources/mu-gts9wifi-reference'
    old = ROOT.parent/'Windows ARM/sources/Mu-Silicium/Binaries/dm2q/QcomPkg/Drivers'
    binaries = reference/'gts9wifi/QcomPkg/Drivers'
    comparison = []
    for path in sorted(binaries.rglob('*.efi')):
        other = old/path.relative_to(binaries)
        comparison.append({'path':str(path.relative_to(binaries)),
                           'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                           'same_as_existing_dm2q':other.exists() and path.read_bytes()==other.read_bytes()})
    def commit(repo):
        return subprocess.check_output(['git','-C',str(ROOT/'sources'/repo),'rev-parse','HEAD'],text=True).strip()
    def config(path):
        return {name:int(value,0) for name,value in re.findall(r'\{"([^"]+)",\s*(0x[0-9A-Fa-f]+|[0-9]+)\}',path.read_text())}
    ours = config(ROOT/'artifacts/source/gts9uPkg/Library/ConfigurationMapLib/ConfigurationMapLib.c')
    theirs = config(reference/'Platforms/Samsung/gts9wifiPkg/Library/ConfigurationMapLib/ConfigurationMapLib.c')
    record = {'Mu_commit':commit('Mu-Silicium-upstream-20261022'),
              'Binaries_commit':commit('Device-Binaries-upstream-20261022'),
              'source_status':'upstream marks internal storage, USB device and mass storage working; Windows/Linux boot not working',
              'binary_comparison':comparison,
              'v6_configuration_delta':{k:{'x910_v6':ours.get(k),'gts9wifi':theirs.get(k)}
                                         for k in sorted(set(ours)|set(theirs)) if ours.get(k)!=theirs.get(k)},
              'v6_changes':['native ClockDxe replaces ClockStubDxe',
                            'EnableDisplayThread 0 -> 1 matching upstream',
                            'read-only native Clock probe after Clock, before ICB'],
              'hardware_validation':'v6 NOT yet boot-tested on X910'}
    (ROOT/'docs/mu-gts9wifi-audit.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'compared_efi':len(comparison),
                      'identical':sum(row['same_as_existing_dm2q'] for row in comparison),
                      'config_delta':record['v6_configuration_delta']},indent=2))


if __name__ == '__main__': main()
