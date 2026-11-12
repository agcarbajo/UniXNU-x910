import sys, struct, bisect, re
sys.path.insert(0,'/Users/agcar/x910-build/27/x910-payload/rounds/ci-re')
from dsc import *
from capstone import *
from capstone.arm64 import *
md=Cs(CS_ARCH_ARM64, CS_MODE_ARM); md.detail=True
d=DSC(); S=Syms(d)

class Img:
    def __init__(self,path):
        self.path=path
        self.base=[a for a,p in d.images if p==path][0]
        self.secs,self.segs=parse_macho(d,self.base)
        self.ranges=[]
        for (sg,sn),lst in self.secs.items():
            for a,s in lst: self.ranges.append((a,a+s,sn))
        self.ranges.sort()
        addrs,names=S.load(path); self.addrs=addrs; self.names=names
    def sec(self,va):
        for a,e,n in self.ranges:
            if a<=va<e: return n
        return None
    def func_bounds(self,va):
        i=bisect.bisect_right(self.addrs,va)-1
        start=self.addrs[i]; j=i+1
        while j<len(self.addrs) and self.addrs[j]==start: j+=1
        end=self.addrs[j] if j<len(self.addrs) else start+0x1000
        return start,end,self.names[i]
    def find(self,name):
        return [self.addrs[i] for i,n in enumerate(self.names) if n==name]

def classname(cls):
    if not cls: return None
    ro=d.ptr(cls+0x20)
    if ro is None: return None
    ro&=~7
    np_=d.ptr(ro+0x18)
    return d.cstr(np_) if np_ else None

def describe(img,va):
    sn=img.sec(va) if img else None
    if sn is None:
        # maybe other image
        n=S.name(va,exact=True)
        if n: return n
        try:
            p=d.ptr(va)
            c=classname(p) if p else None
            if c and re.match(r'^[A-Za-z_][\w.$]*$',c): return 'xcls:%s'%c
            s_=d.cstr(p,100) if p else None
            if s_ and re.match(r'^[A-Za-z_][\w:]*$',s_): return 'xsel?:%s'%s_
            n=S.name(p) if p else None
            if n: return 'xptr:%s'%n
        except Exception: pass
        return None
    if sn=='__cfstring':
        p=d.ptr(va+0x10); l=d.u64(va+0x18)
        s=d.cstr(p,min(l+1 if l else 200,400)) if p else None
        return 'cf"%s"'%s
    if sn=='__objc_selrefs':
        p=d.ptr(va); return 'sel:%s'%d.cstr(p)
    if sn in ('__objc_classrefs','__objc_superrefs'):
        p=d.ptr(va); return 'cls:%s'%classname(p)
    if sn in ('__got','__auth_got'):
        p=d.ptr(va)
        try: c=classname(p) if p else None
        except Exception: c=None
        if c and re.match(r'^[A-Za-z_][\w.$]*$',c): return 'got:cls:%s'%c
        n=S.name(p) if p else None
        if n is None and p: 
            # maybe objc class
            c=classname(p); n='cls:%s'%c if c else hex(p)
        return 'got:%s'%n
    if sn in ('__cstring','__oslogstring','__objc_methname','__objc_classname','__const') :
        s=d.cstr(va,200)
        if sn=='__const': 
            n=S.name(va,exact=True)
            return 'const:%s'%(n if n else '?')
        return '"%s"'%s
    if sn=='__text':
        return S.name(va)
    if sn=='__objc_data':
        try: c=classname(va)
        except Exception: c=None
        if c: return 'class:%s'%c
    if sn in ('__objc_intobj',):
        return 'NSNumber(int)=%d'%d.u64(va+0x10)
    if sn in ('__objc_doubleobj','__objc_floatobj'):
        return 'NSNumber(dbl)=%r'%struct.unpack('<d',d.read(va+0x10,8))[0]
    n=S.name(va,exact=True)
    return '%s:%s'%(sn,n if n else hex(va))

stubcache={}
def resolve_stub(va):
    if va in stubcache: return stubcache[va]
    code=d.read(va,32)
    if not code: return None
    regs={}; res=None; sel=None
    for ins in md.disasm(code,va):
        m=ins.mnemonic; ops=ins.operands
        if m=='adrp': regs[ops[0].reg]=ops[1].imm
        elif m=='add' and len(ops)==3 and ops[2].type==ARM64_OP_IMM and ops[1].reg in regs:
            regs[ops[0].reg]=regs[ops[1].reg]+ops[2].imm
            if ins.reg_name(ops[0].reg)=='x1': sel=d.cstr(regs[ops[0].reg])
        elif m=='ldr' and ops[1].type==ARM64_OP_MEM and ops[1].mem.base in regs:
            a=regs[ops[1].mem.base]+ops[1].mem.disp
            if ins.reg_name(ops[0].reg)=='x1': sel=d.cstr(d.ptr(a))
            regs[ops[0].reg]=('mem',a)
        elif m in ('br','braa','brab','braaz'):
            r=regs.get(ops[0].reg)
            if isinstance(r,tuple): t=d.ptr(r[1])
            else: t=r
            n=S.name(t) if t else None
            res=n
            if sel: res='msgSend$%s'%sel if n and 'objc_msgSend' in n else '%s [x1=%s]'%(n,sel)
            break
        elif m=='b':
            t=ops[0].imm; n=S.name(t)
            res=n
            if sel: res='msgSend$%s'%sel
            break
        else: break
    stubcache[va]=res
    return res

def dis(img,start,end=None,out=sys.stdout):
    if end is None:
        s,end,n=img.func_bounds(start)
    code=d.read(start,end-start)
    regs={}
    for ins in md.disasm(code,start):
        m=ins.mnemonic; ops=ins.operands; ann=''
        try:
            if m=='adrp':
                regs[ops[0].reg]=ops[1].imm
            elif m=='add' and len(ops)==3 and ops[2].type==ARM64_OP_IMM and ops[1].reg in regs and not isinstance(regs[ops[1].reg],tuple):
                a=regs[ops[1].reg]+ops[2].imm; regs[ops[0].reg]=a
                ds=describe(img,a); ann=ds if ds else hex(a)
            elif m in ('ldr','ldrsw','ldp','ldrb','ldrh','ldur','str','stp') and len(ops)>=2 and ops[-1].type==ARM64_OP_MEM and ops[-1].mem.base in regs and not isinstance(regs[ops[-1].mem.base],tuple):
                a=regs[ops[-1].mem.base]+ops[-1].mem.disp
                ds=describe(img,a); ann='[%s] %s'%(hex(a),ds if ds else '')
                if m.startswith('ldr'): regs[ops[0].reg]=('mem',a)
                if m=='ldr' and img.sec(a) in ('__objc_selrefs',): pass
            elif m=='bl' or m=='b':
                t=ops[0].imm
                if img.sec(t)=='__text':
                    if m=='bl' or not (start<=t<end):
                        ann=S.name(t)
                else:
                    ann=resolve_stub(t) or S.name(t) or ''
                if m=='bl':
                    for r in list(regs.keys()):
                        if ins.reg_name(r) in ('x0','x1','x2','x3','x4','x5','x6','x7','x8','x9','x10','x11','x12','x13','x14','x15','x16','x17'): regs.pop(r,None)
            elif m in ('mov',) and len(ops)==2 and ops[1].type==ARM64_OP_REG and ops[1].reg in regs:
                regs[ops[0].reg]=regs[ops[1].reg]
            elif m in ('cbz','cbnz','tbz','tbnz','b.eq','b.ne'):
                pass
            else:
                if len(ops)>0 and ops[0].type==ARM64_OP_REG and m not in ('cmp','tst','cmn') and not m.startswith('st'):
                    regs.pop(ops[0].reg,None)
        except Exception as e:
            ann='ERR %s'%e
        print('%x: %-8s %-40s %s'%(ins.address,m,ins.op_str,('; '+ann) if ann else ''),file=out)

if __name__=='__main__':
    path=sys.argv[1]; img=Img(path)
    for arg in sys.argv[2:]:
        if arg.startswith('0x'):
            st=int(arg,16); s,e,n=img.func_bounds(st)
            print('==== %s @%x-%x'%(n,s,e)); dis(img,s,e)
        else:
            for a in img.find(arg):
                s,e,n=img.func_bounds(a)
                print('==== %s @%x-%x'%(n,s,e)); dis(img,s,e)
