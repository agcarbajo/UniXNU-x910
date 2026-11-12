#!/usr/bin/env python3
"""Run the inspected HackiOS pure-host protocol tests in an LF Linux checkout."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'sources/hackios-xnu-kernel'
CHECKOUT = Path('/home/agcar/hackios-reference-20261022')

def main():
    if not CHECKOUT.exists():
        subprocess.run(['git','-c','core.autocrlf=false','clone','--no-hardlinks',str(SOURCE),str(CHECKOUT)], check=True)
    expected = subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'], text=True).strip()
    actual = subprocess.check_output(['git','-C',str(CHECKOUT),'rev-parse','HEAD'], text=True).strip()
    if expected != actual: raise RuntimeError('reference commit mismatch')
    results = []
    for name in ['qmi-test', 'wpa-test']:
        result = subprocess.run(['bash',f'tools/{name}/run.sh'], cwd=CHECKOUT,
                                 text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        record = {'suite':name,'exit_code':result.returncode,'output':result.stdout}
        results.append(record)
        print(json.dumps(record))
    report = {'date':'2026-10-22','commit':actual,'hardware_access':False,
              'environment':'WSL Ubuntu; clean LF checkout of the inspected commit',
              'scope':'QMI helpers without external ath11k tables, and synthetic WPA2 vectors only',
              'results':results}
    (ROOT/'docs/hackios-host-tests.json').write_text(json.dumps(report,indent=2)+'\n')
    return int(any(r['exit_code'] for r in results))

if __name__ == '__main__': raise SystemExit(main())
