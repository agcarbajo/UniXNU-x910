import sys, struct, subprocess, re
path=sys.argv[1]; targets=sys.argv[2:]
data=open(path,'rb').read()
out=subprocess.run(['otool','-l',path],capture_output=True,text=True).stdout
secs=[(int(m.group(3),16),int(m.group(4),16),int(m.group(5)),m.group(1)) for m in re.finditer(r'sectname (\S+)\n\s+segname (\S+)\n\s+addr (0x[0-9a-f]+)\n\s+size (0x[0-9a-f]+)\n\s+offset (\d+)',out)]
def off2va(o):
    for a,s,fo,n in secs:
        if fo<=o<fo+s: return a+(o-fo),n
want={}
for t in targets:
    b=t.encode()
    i=data.find(b)
    while i>=0:
        va,n=off2va(i)
        want[va]=t+' @'+n
        i=data.find(b,i+1)
ta,ts,to=[(a,s,o) for a,s,o,n in secs if n=='__text'][0]
n=ts//4; ins=struct.unpack_from('<%dI'%n,data,to)
for i in range(n-1):
    w=ins[i]
    if (w & 0x9f000000)==0x90000000:
        rd=w&31
        imm=((((w>>5)&0x7ffff)<<2)|((w>>29)&3))<<12
        if imm&(1<<32): imm-=1<<33
        page=((ta+4*i)&~0xfff)+imm
        for j in range(i+1,min(i+4,n)):
            w2=ins[j]
            if (w2 & 0xffc00000)==0x91000000 and ((w2>>5)&31)==rd:
                v=page+((w2>>10)&0xfff)
                if v in want: print(hex(ta+4*i),want[v])
                break
