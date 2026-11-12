"""Fetch pinned OS and SystemOS AEA inputs to F:, without device access."""
from pathlib import Path
from types import SimpleNamespace
import json
import shutil
from fetch_inputs import PROFILE, Ipsw, tomllib

out = Path('F:/Codex/X910-iPadOS27')
out.mkdir(parents=True, exist_ok=True)
if shutil.disk_usage(out).free < 30*1024**3:
    raise SystemExit('Need 30 GiB free for volume inputs and later processing')
profile = tomllib.loads(PROFILE.read_text())
context = SimpleNamespace(board=profile, out_root=out, option_text=lambda *a: None)
source = Ipsw(context)
result = {}
for name in ('Cryptex1,SystemOS', 'OS'):
    member, size, _ = source.info(name)
    if not 0 < size < 10*1024**3 or not member.endswith('.aea'):
        raise ValueError((name, member, size))
    print(f'Fetching {name}: {member} ({size} bytes)', flush=True)
    path = source.extract(name)
    record = json.loads(path.with_suffix(path.suffix+'.json').read_text())
    result[name] = dict(path=str(path), **record)
    (out/'volume-inputs.json').write_text(json.dumps(result, indent=2)+'\n')
    print(f'Verified download {name}: {record["sha256"]}', flush=True)
