import sys,os,re,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import dsc,dis
def cstr(va):
    b=dsc.read(va,200);return b.split(b'\0')[0].decode('latin1')
def stub(va):
    L=dis.dis(va,16);page=None;sel=None
    for l in L:
        m=re.search(r'adrp\s+x1,.*page (\w+)',l)
        if m:page=int(m.group(1),16)
        m=re.search(r'ldr\s+x1, \[x1, #(\d+)\]',l)
        if m and page is not None:
            p=struct.unpack('<Q',dsc.read(page+int(m.group(1)),8))[0]&0xfffffffff
            return cstr(p)
    return ' | '.join(L)
for a in sys.argv[2:]:print(a,stub(int(a,16)))
