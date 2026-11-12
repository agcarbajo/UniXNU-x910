# usage: dis.py BINARY VA BEFORE AFTER
import sys, struct, subprocess, re
from capstone import *
path=sys.argv[1]; va=int(sys.argv[2],16); before=int(sys.argv[3]); after=int(sys.argv[4])
data=open(path,'rb').read()
out=subprocess.run(['otool','-l',path],capture_output=True,text=True).stdout
m=re.search(r'sectname __text\n\s+segname __TEXT\n\s+addr (0x[0-9a-f]+)\n\s+size (0x[0-9a-f]+)\n\s+offset (\d+)',out)
ta,ts,to=int(m.group(1),16),int(m.group(2),16),int(m.group(3))
md=Cs(CS_ARCH_ARM64, CS_MODE_ARM)
s=va-4*before
code=data[to+(s-ta):to+(s-ta)+4*(before+after)]
for i in md.disasm(code,s):
    print(hex(i.address),i.mnemonic,i.op_str)
