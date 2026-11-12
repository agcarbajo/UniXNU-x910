"""Nonterminal source entry markers; Apple executable bytes remain immutable."""
import hashlib, json, struct, subprocess, sys
from pathlib import Path
from prepare_launchd_prefix import branch, macho, backed_offset, inspect

ROOT=Path(__file__).resolve().parents[1]
base=ROOT/'artifacts/xnu-launchd-prefix-v4'
out=ROOT/'artifacts/xnu-security-stages'
out.mkdir(exist_ok=False)
data=bytearray((base/'kernel.macho').read_bytes())
assert hashlib.sha256(data).hexdigest()=='4a66681191bf675f16008d0bd4b02e987dfab8bf8a76b4f5c399c6dd0754acbc'
m=json.loads((base/'manifest.json').read_text())
original=(ROOT/'artifacts/xnu-macos/download-pmgr-aes/q2q-xnu-source-11/kernel.source.arm64.macho').read_bytes()
assert hashlib.sha256(original).hexdigest()==m['source_sha256']
im,orig=macho(data),macho(original)
names={r[2]:int(r[0],16) for l in subprocess.check_output(['llvm-nm-22','--defined-only',base/'kernel.macho'],text=True).splitlines() if len(r:=l.split())==3}
def off(va,n=4): return backed_offset(im['segments'],va,n,len(data))
for name in ('__bcopyin','_load_init_program_at_path'):
    va=names[name]; src=backed_offset(orig['segments'],va,4,len(original))
    data[off(va):off(va)+4]=original[src:src+4]
entry=int(inspect(data)['entry_va'],16); cave=entry+0x78
data[off(cave,192):off(cave,192)+192]=bytes(192)
stages=[('security','__ZN12KLDBootstrap22loadSecurityExtensionsEv',0x000000ff),('policy','_mac_policy_register',0x0000ffff),('init','_load_init_program_at_path',0x00ffff00)]
asm='.text\n.global _start\n_start:\n'
for label,name,color in stages:
    va=names[name]; word=struct.unpack_from('<I',data,off(va))[0]
    assert word & 0xffc003ff == 0xd10003ff or word & 0xffc003e0 == 0xa98003e0, (name,hex(word))
    asm+=f'.global stage_{label}, done_{label}\nstage_{label}:\n mov w12, #{color & 65535}\n movk w12, #{color >> 16}, lsl #16\n adr x14, done_{label}\n b paint\ndone_{label}:\n .inst {word:#x}\n b resume_{label}\n'
asm+='''paint:
 adrp x9, vinfo+16
 ldr x9, [x9, :lo12:vinfo+16]
 cbz x9, finish
 mov x11, #65536
1:
 str w12, [x9], #4
 subs x11, x11, #1
 b.ne 1b
 dsb sy
finish:
 br x14
'''
(out/'stages.S').write_text(asm)
subprocess.run(['clang-22','--target=aarch64-none-elf','-c',out/'stages.S','-o',out/'stages.o'],check=True)
subprocess.run(['ld.lld-22',f'-Ttext={cave:#x}','--entry=_start',f"--defsym=vinfo={names['_vinfo']:#x}",*[f'--defsym=resume_{label}={names[name]+4:#x}' for label,name,color in stages],out/'stages.o','-o',out/'stages.elf'],check=True)
subprocess.run(['llvm-objcopy-22','-O','binary',out/'stages.elf',out/'stages.bin'],check=True)
code=(out/'stages.bin').read_bytes(); assert len(code)<=192
data[off(cave,len(code)):off(cave,len(code))+len(code)]=code
labels={r[2]:int(r[0],16) for l in subprocess.check_output(['llvm-nm-22',out/'stages.elf'],text=True).splitlines() if len(r:=l.split())==3}
for label,name,color in stages: struct.pack_into('<I',data,off(names[name]),branch(names[name],labels['stage_'+label]))
report=json.loads((base/'kernel.json').read_text())
for e in report['extents']:
    if e['segment']=='__TEXT_EXEC': assert hashlib.sha256(data[off(e['va'],e['size']):off(e['va'],e['size'])+e['size']]).hexdigest()==report['original_executable_sha256'][e['module']]
(out/'kernel.macho').write_bytes(data)
report['candidate_sha256']=hashlib.sha256(data).hexdigest()
(out/'kernel.json').write_text(json.dumps(report,indent=2)+'\n')
import shutil
for file in ('kernel.macho.adt','kernel.macho.trustcache','restore-apfs.img'): shutil.copyfile(base/file,out/file)
m.update(kernel_sha256=report['candidate_sha256'],launchd_prefix_checkpoint=False,init_yellow_marker=True,security_stages=True,stage_addresses={label:{'entry':labels['stage_'+label],'done':labels['done_'+label],'color':color} for label,name,color in stages},kind='Nonterminal security/policy/init source entry markers; not iPadOS desktop')
(out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
(out/'validation.json').write_text(json.dumps(inspect(data),indent=2)+'\n')
print(json.dumps(m['stage_addresses'],indent=2))

