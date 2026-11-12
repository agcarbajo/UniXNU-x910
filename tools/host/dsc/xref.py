import sys,os,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import dsc,images
def section(img,seg,sec):
    for n,s,va,sz in images.segs(img):
        if n==seg and s==sec:return va,sz
def cfstrings(img,target):
    va,sz=section(img,'__DATA_CONST','__cfstring') or section(img,'__DATA','__cfstring')
    b=dsc.read(va,sz);out=[]
    for i in range(0,sz,32):
        p=struct.unpack_from('<Q',b,i+16)[0]&0xfffffffff
        if p==target:out.append(va+i)
    return out
def xrefs(img,targets):
    va,sz=section(img,'__TEXT','__text');b=dsc.read(va,sz);regs={};hits=[]
    for i in range(0,sz,4):
        w=struct.unpack_from('<I',b,i)[0];pc=va+i
        if w&0x9f000000==0x90000000:
            imm=((w>>29)&3)|(((w>>5)&0x7ffff)<<2)
            if imm&(1<<20):imm-=1<<21
            regs[w&31]=(pc&~0xfff)+(imm<<12);continue
        if w&0xffc00000==0x91000000:  # add imm
            rn=(w>>5)&31
            if rn in regs:
                a=regs[rn]+((w>>10)&0xfff)
                if a in targets:hits.append((pc,a))
        elif w&0xffc00000==0xf9400000: # ldr x imm
            rn=(w>>5)&31
            if rn in regs:
                a=regs[rn]+((w>>10)&0xfff)*8
                if a in targets:hits.append((pc,a))
    return hits
if __name__=='__main__':
    img=int(sys.argv[2],16);t=int(sys.argv[3],16)
    cf=cfstrings(img,t);print('cfstrings',[hex(c) for c in cf])
    for pc,a in xrefs(img,set(cf)|{t}):print('xref',hex(pc),hex(a))
