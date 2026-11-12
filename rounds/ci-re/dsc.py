import struct, os, mmap, bisect, sys, re
D='/Volumes/Rave24A446.J817J818J820J821SystemCryptex/System/Library/Caches/com.apple.dyld/'
BASE=0x180000000
class DSC:
    def __init__(self):
        self.maps=[]  # (start,end,mm,fileoff)
        names=sorted(os.listdir(D))
        self.files={}
        for n in names:
            if not n.startswith('dyld_shared_cache_arm64e'): continue
            if n.endswith('.symbols') or n.endswith('.map') or n.endswith('.atlas'): continue
            f=open(D+n,'rb'); mm=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
            self.files[n]=mm
            if mm[:4]!=b'dyld': continue
            mo,mc=struct.unpack_from('<II',mm,0x10)
            for i in range(mc):
                a,s,fo,mx,ip=struct.unpack_from('<QQQII',mm,mo+i*32)
                self.maps.append((a,a+s,mm,fo,n))
        self.maps.sort(key=lambda x:x[0])
        self.starts=[m[0] for m in self.maps]
        mm=self.files['dyld_shared_cache_arm64e']
        io,ic=struct.unpack_from('<II',mm,0x1c0)
        self.images=[]
        for i in range(ic):
            a,mt,ino,po,pad=struct.unpack_from('<QQQII',mm,io+i*32)
            p=mm[po:mm.find(b'\0',po)].decode()
            self.images.append((a,p))
        oo,osz=struct.unpack_from('<QQ',mm,0x1d0)
        self.objcopt=BASE+oo
    def loc(self,va):
        i=bisect.bisect_right(self.starts,va)-1
        if i<0: return None
        a,e,mm,fo,n=self.maps[i]
        if va>=e: return None
        return mm,fo+(va-a)
    def read(self,va,n):
        l=self.loc(va)
        if not l: return None
        mm,o=l; return mm[o:o+n]
    def u32(self,va): b=self.read(va,4); return struct.unpack('<I',b)[0] if b else None
    def u64(self,va): b=self.read(va,8); return struct.unpack('<Q',b)[0] if b else None
    def i32(self,va): b=self.read(va,4); return struct.unpack('<i',b)[0] if b else None
    def cstr(self,va,mx=512):
        l=self.loc(va)
        if not l: return None
        mm,o=l; e=mm.find(b'\0',o,o+mx)
        if e<0: e=o+mx
        try: return mm[o:e].decode('utf-8','replace')
        except: return None
    def ptr(self,va):
        v=self.u64(va)
        if v is None: return None
        if v==0: return 0
        return BASE+(v & 0x3FFFFFFFF)
    def decptr(self,v):
        if v==0: return 0
        return BASE+(v & 0x3FFFFFFFF)

def parse_macho(d, base):
    """return dict of sections name->(addr,size) and segments"""
    magic,cpu,sub,ft,ncmds,szcmds,flags,res=struct.unpack('<IiiIIIII',d.read(base,32))
    off=base+32; secs={}; segs={}
    for i in range(ncmds):
        cmd,sz=struct.unpack('<II',d.read(off,8))
        if cmd==0x19:
            b=d.read(off,sz)
            segname=b[8:24].split(b'\0')[0].decode()
            vmaddr,vmsize,fo,fs,mp,ip,ns,fl=struct.unpack_from('<QQQQiiII',b,24)
            segs[segname]=(vmaddr,vmsize)
            for j in range(ns):
                s=b[72+80*j:72+80*(j+1)]
                sn=s[:16].split(b'\0')[0].decode(); sg=s[16:32].split(b'\0')[0].decode()
                a,size=struct.unpack_from('<QQ',s,32)
                secs.setdefault((sg,sn),[]).append((a,size))
        off+=sz
    return secs,segs

NMCACHE='/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/scratchpad/nmcache2/'
EXTR='/Volumes/DATA/x910-dsc-24A446'
import subprocess, json
class Syms:
    def __init__(self,d):
        self.d=d; self.img_sorted=sorted(d.images); self.istarts=[a for a,p in self.img_sorted]
        self.loaded={}; os.makedirs(NMCACHE,exist_ok=True)
    def image_for(self,va):
        i=bisect.bisect_right(self.istarts,va)-1
        if i<0: return None
        return self.img_sorted[i]
    def load(self,path):
        if path in self.loaded: return self.loaded[path]
        cf=NMCACHE+path.replace('/','_')+'.txt'
        if not os.path.exists(cf):
            env=dict(os.environ); env['DEVELOPER_DIR']='/Applications/Xcode_26.6.app/Contents/Developer'
            p=EXTR+path
            if not os.path.exists(p): open(cf,'w').close()
            else:
                out=subprocess.run(['xcrun','nm','-n','--defined-only',p],capture_output=True,text=True,env=env).stdout
                open(cf,'w').write(out)
        addrs=[];names=[]
        for line in open(cf):
            parts=line.rstrip('\n').split(' ',2)
            if len(parts)<3: continue
            try: a=int(parts[0],16)
            except: continue
            if parts[1] in ('t','T','s','S','d','D','b','B'):
                addrs.append(a); names.append(parts[2])
        r=(addrs,names); self.loaded[path]=r; return r
    def name(self,va,exact=False):
        im=self.image_for(va)
        if not im: return None
        a0,path=im
        addrs,names=self.load(path)
        i=bisect.bisect_right(addrs,va)-1
        if i<0: return None
        if exact and addrs[i]!=va: return None
        off=va-addrs[i]
        n=names[i]
        return n if off==0 else '%s+0x%x'%(n,off)

GLOBAL_LIBS=['/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation','/System/Library/Frameworks/Foundation.framework/Foundation',
 '/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit','/System/Library/Frameworks/QuartzCore.framework/QuartzCore','/usr/lib/libMobileGestalt.dylib',
 '/usr/lib/system/libdispatch.dylib','/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices','/usr/lib/libobjc.A.dylib',
 '/System/Library/Frameworks/IOSurface.framework/IOSurface','/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/IOMobileFramebuffer']
_orig_name=Syms.name
def _gname(self,va,exact=False):
    if not hasattr(self,'g'):
        A=[];N=[]
        for p in GLOBAL_LIBS:
            a,n=self.load(p)
            A+=a;N+=n
        z=sorted(zip(A,N)); self.g=([x for x,_ in z],[y for _,y in z])
    A,N=self.g
    i=bisect.bisect_right(A,va)-1
    if i>=0 and A[i]==va: return N[i]
    if i>=0 and va-A[i]<0x40 and not exact:
        r=_orig_name(self,va,exact)
        im=self.image_for(va)
        # prefer global if the image guess is off
        if r is None or '+0x' in r: return '%s+0x%x'%(N[i],va-A[i])
    return _orig_name(self,va,exact)
Syms.name=_gname
