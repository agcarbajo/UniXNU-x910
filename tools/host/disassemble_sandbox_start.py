from pathlib import Path
import json,sys,subprocess
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
import native_prelink as n
p=ROOT/'artifacts/xnu-apfs-aes-sandbox/kernel.macho';d=p.read_bytes();m=n.macho(d);a=0xfffffff0059f3384;o=n.backed_offset(m['segments'],a,0x80,len(d));b=d[o:o+0x80]
r=subprocess.run(['llvm-mc-22','--disassemble','--triple=aarch64'],input=' '.join('0x%02x'%v for v in b),text=True,capture_output=True);print(r.stdout)
