import sys,os,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import dsc
main=[f for f in sorted(set(m[4] for m in dsc.maps)) if f.endswith('arm64e') or f.endswith('arm64')][0]
h=open(main,'rb').read(0x300)
off,cnt=struct.unpack_from('<2I',h,0x1c0)
b=open(main,'rb')
b.seek(off);t=b.read(cnt*32)
imgs=[]
for i in range(cnt):
    addr,mt,ino,po,pad=struct.unpack_from('<3Q2I',t,i*32)
    b.seek(po);p=b.read(200).split(b'\0')[0].decode()
    imgs.append((addr,p))
imgs.sort()
def which(va):
    best=None
    for a,p in imgs:
        if a<=va:best=(a,p)
    return best
def segs(addr):
    h=dsc.read(addr,0x8000);nc=struct.unpack_from('<I',h,16)[0];o=32;out=[]
    for _ in range(nc):
        c,sz=struct.unpack_from('<2I',h,o)
        if c==0x19:
            name=h[o+8:o+24].split(b'\0')[0].decode();va,vs=struct.unpack_from('<2Q',h,o+24);ns=struct.unpack_from('<I',h,o+64)[0]
            for k in range(ns):
                so=o+72+k*80;sn=h[so:so+16].split(b'\0')[0].decode();sva,ssz=struct.unpack_from('<2Q',h,so+32);out.append((name,sn,sva,ssz))
        o+=sz
    return out
if __name__=='__main__':
    for a in sys.argv[2:]:
        r=which(int(a,16));print(a,hex(r[0]),r[1])
