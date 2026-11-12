import sys, struct, subprocess, bisect
from capstone import *
K=sys.argv[1]
data=open(K,'rb').read()
ncmds=struct.unpack_from('<I',data,16)[0]; off=32; segs=[]
for i in range(ncmds):
    cmd,sz=struct.unpack_from('<II',data,off)
    if cmd==0x19:
        name=data[off+8:off+24].split(b'\0')[0].decode()
        vm,vs,fo,fs=struct.unpack_from('<QQQQ',data,off+24)
        segs.append((vm,vs,fo,fs,name))
    off+=sz
def f2(va):
    for vm,vs,fo,fs,n in segs:
        if vm<=va<vm+fs: return fo+va-vm
syms={}
out=subprocess.run(['xcrun','nm','-n',K],capture_output=True,text=True).stdout
A=[];N=[]
for l in out.splitlines():
    p=l.split()
    if len(p)>=3:
        try: A.append(int(p[0],16)); N.append(p[2])
        except: pass
def name(va):
    i=bisect.bisect_right(A,va)-1
    return N[i] if i>=0 and A[i]==va else (('%s+0x%x'%(N[i],va-A[i])) if i>=0 else hex(va))
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
s=int(sys.argv[2],16); e=int(sys.argv[3],16)
o=f2(s)
for ins in md.disasm(data[o:o+(e-s)],s):
    ann=''
    if ins.mnemonic in ('bl','b') and ins.op_str.startswith('#'):
        ann=name(int(ins.op_str[1:],16))
    if len(sys.argv)<5 or ann: print('%x: %-8s %-30s %s'%(ins.address,ins.mnemonic,ins.op_str,ann))
