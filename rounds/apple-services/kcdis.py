import struct,sys,capstone
f=open(sys.argv[1],'rb').read()
ncmds,=struct.unpack_from('<I',f,16);off=32;segs=[]
for i in range(ncmds):
    cmd,sz=struct.unpack_from('<II',f,off)
    if cmd==0x19:
        vm,vs,fo,fs=struct.unpack_from('<QQQQ',f,off+24);segs.append((vm,vs,fo,fs,f[off+8:off+24].rstrip(b'\0')))
    off+=sz
def fo(va):
    for vm,vs,o,fs,n in segs:
        if vm<=va<vm+fs: return o+va-vm
va=int(sys.argv[2],16);n=int(sys.argv[3]) if len(sys.argv)>3 else 40
md=capstone.Cs(capstone.CS_ARCH_ARM64,capstone.CS_MODE_ARM)
o=fo(va)
for ins in md.disasm(f[o:o+4*n],va): print(hex(ins.address),ins.mnemonic,ins.op_str)
def strat(va):
    o=fo(va); return f[o:f.index(b'\0',o)] if o else None
if len(sys.argv)>4:
    for a in sys.argv[4:]: print(a, strat(int(a,16)))
