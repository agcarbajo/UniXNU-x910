"""Audit NativeAES dispatch against the pinned, unchanged target Apple table."""
from pathlib import Path
import argparse, hashlib, json, re, struct, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho, backed_offset
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--candidate',type=Path,required=True)
p.add_argument('--ci-artifact',type=Path,required=True)
a=p.parse_args()
aes_object=a.ci_artifact/'aes-objects/NativeAES.o'
assert aes_object.is_file(), 'CI source AES object required'
data=a.candidate.read_bytes(); image=macho(data)
plan=json.loads(a.candidate.with_suffix('.json').read_text())
assert hashlib.sha256(data).hexdigest()==plan['candidate_sha256']
assert plan['original_sha256']=='f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7'
names={r[2]:int(r[0],16) for line in subprocess.check_output(['llvm-nm-22','--defined-only',a.candidate],text=True).splitlines() if len(r:=line.split())==3}
def read(va,n):
    off=backed_offset(image['segments'],va,n,len(data));return data[off:off+n]
def ptr(va):return struct.unpack('<Q',read(va,8))[0]
module=[e for e in plan['extents'] if e['module']=='com.apple.iokit.IOCryptoAcceleratorFamily']
const=next(e for e in module if e['segment']=='__DATA_CONST')
algorithm=names['__ZN16IOAESAccelerator16getAlgorithmNameEv']
tables=[va for va in range(const['va'],const['va']+const['size']-(181+2)*8+1,8) if read(va,16)==bytes(16) and ptr(va+16+168*8)==algorithm]
assert len(tables)==1, tables
original=tables[0]; own=names['__ZTV9NativeAES']+16
overrides={0,1,7,86,111,117,168,169,170,171,172}
rows=[]
for slot in range(181):
    target=ptr(own+slot*8)
    if slot in overrides:
        valid=[name for name,va in names.items() if va==target and '9NativeAES' in name]
        assert valid, (slot,hex(target))
    else:
        assert target==ptr(original+16+slot*8),(slot,hex(target),hex(ptr(original+16+slot*8)))
    rows.append(dict(slot=slot,target=hex(target),source_override=slot in overrides))
# Every original import is pinned in the upstream recorded assembly.
recorded=(ROOT/'sources/UniXNU/scripts/data/native-aes-original-bindings.S').read_text()
bindings={n:int(v,16) for n,v in re.findall(r'^\.set (\S+), (0x[0-9a-f]+)$',recorded,re.M)}
for name,va in bindings.items(): assert names.get(name)==va,(name,names.get(name),va)
for e in plan['extents']:
    if e['segment']=='__TEXT_EXEC':
        assert hashlib.sha256(read(e['va'],e['size'])).hexdigest()==plan['original_executable_sha256'][e['module']]
result=dict(passed=True,kernel_sha256=hashlib.sha256(data).hexdigest(),slots=181,original_vtable=hex(original),original_bindings=len(bindings),dispatch=rows,physical_tablet=False,runtime_qualified=False,ci_aes_object_sha256=hashlib.sha256(aes_object.read_bytes()).hexdigest())
(a.candidate.parent/'aes-abi-audit.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS: 181 NativeAES dispatch slots, pinned original imports and unchanged original executables')
