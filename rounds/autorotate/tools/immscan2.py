import sys, struct, subprocess, re
path=sys.argv[1]; imms=[int(x,16) for x in sys.argv[2:]]
data=open(path,'rb').read()
out=subprocess.run(['otool','-l',path],capture_output=True,text=True).stdout
secs=[(int(m.group(3),16),int(m.group(4),16),int(m.group(5)),m.group(1)) for m in re.finditer(r'sectname (\S+)\n\s+segname (\S+)\n\s+addr (0x[0-9a-f]+)\n\s+size (0x[0-9a-f]+)\n\s+offset (\d+)',out)]
def cstr(va):
    for a,s,o,n in secs:
        if a<=va<a+s and n in ('__cstring','__oslogstring','__const'):
            o2=o+va-a; e=d0.find(b'\0',o2,o2+80); return d0[o2:e].decode('utf-8','replace')
    return None
d0=data
ta,ts,to=[(a,s,o) for a,s,o,n in secs if n=='__text'][0]
n=ts//4; ins=struct.unpack_from('<%dI'%n,data,to)
def adrp_add(i,reg):
    for j in range(i,max(0,i-12),-1):
        w=ins[j]
        if (w & 0xffc00000)==0x91000000 and (w&31)==reg:
            rn=(w>>5)&31; lo=(w>>10)&0xfff
            for k in range(j-1,max(0,j-6),-1):
                w2=ins[k]
                if (w2 & 0x9f000000)==0x90000000 and (w2&31)==rn:
                    imm=((((w2>>5)&0x7ffff)<<2)|((w2>>29)&3))<<12
                    if imm&(1<<32): imm-=1<<33
                    return ((ta+4*k)&~0xfff)+imm+lo
    return None
for i,w in enumerate(ins):
    for imm in imms:
        if (w & 0x7fffffe0)==(0x52800000|(imm<<5)):
            near=[]
            for j in range(max(0,i-6),min(n,i+7)):
                w2=ins[j]
                if (w2 & 0x7f800000)==0x52800000 and j!=i: near.append('w%d=%#x'%(w2&31,(w2>>5)&0xffff))
            s=None
            for r in (1,0,2):
                v=adrp_add(i,r)
                if v: s=cstr(v)
                if s: break
            print(hex(ta+4*i),'%#x'%imm,'w%d'%(w&31),' '.join(near),'|',s)
