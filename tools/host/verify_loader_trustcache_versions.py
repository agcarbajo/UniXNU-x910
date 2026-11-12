from pathlib import Path
import sys,struct,subprocess,json
sys.path.insert(0,'tools')
from build_trustcache_sidecar import load_module,build_bundle
out=Path('artifacts/darwinboot-owned-tcv1')
base=build_bundle([load_module('restore')])[0]
cases=[]
for key in ('restore','static','system'):
 cases.append((key,build_bundle([load_module(key)])[0],True))
for name,offset,value in [('bad_version',8,3),('oversize_entries',28,0xffffffff),('bad_offset',4,9),('oversize_modules',0,0xffffffff)]:
 b=bytearray(base);struct.pack_into('<I',b,offset,value);cases.append((name,b,False))
cases.append(('truncated',base[:-1],False))
b=bytearray(base);b[8+24+20]=0;cases.append(('invalid_hash_type',b,False))
b=bytearray(base);b[8+24+22:8+24+44]=b[8+24:8+24+22];cases.append(('duplicate_hash',b,False))
results=[]
for name,data,expected in cases:
 p=out/('case-'+name+'.bin');p.write_bytes(data)
 r=subprocess.run([str(out/'validator-test'),str(p)],capture_output=True)
 assert r.returncode in (0,1),(name,r.returncode,r.stderr)
 assert (r.returncode==0)==expected,(name,r.returncode)
 results.append({'case':name,'accepted':r.returncode==0,'expected':expected})
(out/'validator-results.json').write_text(json.dumps(results,indent=2)+'\n')
print('PASS:',len(results),'cases executed against actual C loader validator')
