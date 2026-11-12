#!/usr/bin/env python3
"""Pin inspected public repositories without downloading or executing their builds."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def git(repo, *args): return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()

def main():
    records = []
    repos = sorted(p for p in (ROOT/'sources').iterdir() if (p/'.git').exists())
    repos += [ROOT/'sources/UniXNU/drivers'/n for n in ['DarwinBoot','NativeUfs','NativeAdreno','ArmDTPlatform']]
    for repo in repos:
        record = {'local_path': repo.relative_to(ROOT).as_posix(),
                  'origin': git(repo, 'remote', 'get-url', 'origin'),
                  'commit': git(repo, 'rev-parse', 'HEAD'),
                  'commit_timestamp_declared': git(repo, 'log', '-1', '--format=%cI'),
                  'subject': git(repo, 'log', '-1', '--format=%s')}
        record['license_files'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in repo.glob('*LICENSE*') if p.is_file()}
        records.append(record)
    path = ROOT/'docs/sources-2026-10-22.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'review_date': '2026-10-22', 'repositories': records}, indent=2)+'\n')
    print(f'Pinned {len(records)} repository/submodule snapshots in {path.name}')

if __name__ == '__main__': main()
