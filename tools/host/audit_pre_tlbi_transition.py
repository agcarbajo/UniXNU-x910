"""Check actual loader encodings and the kernel's own pre-MMU invalidation."""
from pathlib import Path
import hashlib,json,struct,subprocess
from prepare_launchd_prefix import macho,backed_offset,branch,inspect
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'artifacts/darwinboot-transition-pre-tlbi'
b=(out/'DarwinBootPreTlbi.efi').read_bytes()
prefix=bytes.fromhex('df4f03d5ec0304aaed0305aa')
assert b.count(prefix)==1
start=b.index(prefix);end=b.index(struct.pack('<I',0xd61f0020),start)+4
code=b[start:end];words=struct.unpack('<'+'I'*(len(code)//4),code)
seq=(0xd508871f,0xd5033f9f,0xd5033fdf)
hits=[i for i in range(len(words)-2) if words[i:i+3]==seq]
assert len(hits)==1 and words.count(0xd508871f)==1
msr=words.index(0xd5181004)
assert hits[0]<msr and words[msr+1]==0xd5033fdf
k=ROOT/'artifacts/xnu-entry-mmu-sandbox/kernel.macho'
data=k.read_bytes();image=macho(data)
names={r[2]:int(r[0],16) for l in subprocess.check_output(['llvm-nm-22','--defined-only',k],text=True).splitlines() if len(r:=l.split())==3}
first=names['_start_first_cpu'];at=backed_offset(image['segments'],first,2048,len(data))
ops=struct.unpack_from('<512I',data,at)
entry=int(inspect(data)['entry_va'],16);cave=entry+0x78+0x60
hooks=[first+i*4 for i,w in enumerate(ops) if w==branch(first+i*4,cave)]
tlbis=[first+i*4 for i,w in enumerate(ops) if w==0xd508871f]
assert len(hooks)==1 and tlbis and min(tlbis)<hooks[0]
co=backed_offset(image['segments'],cave,96,len(data));probe=struct.unpack_from('<24I',data,co)
assert 0xd5181000 in probe
report=dict(passed=True,loader_sha256=hashlib.sha256(b).hexdigest(),entry_file_offset=start,entry_bytes=len(code),tlbi_word_index=hits[0],sctlr_word_index=msr,barriers_preserved=True,tlbi_count=1,kernel_sha256=hashlib.sha256(data).hexdigest(),kernel_pre_mmu_tlbi_va=[hex(v) for v in tlbis if v<hooks[0]],kernel_mmu_probe_hook_va=hex(hooks[0]),kernel_mmu_probe_cave_va=hex(cave))
(out/'transition-order-audit.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
