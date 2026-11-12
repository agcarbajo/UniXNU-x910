import sys, struct, pickle, os
sys.path.insert(0,'/Users/agcar/x910-build/27/x910-payload/rounds/ci-re')
from cbdis import *
def sx(v,b): return v-(1<<b) if v&(1<<(b-1)) else v
def build(img):
    pk='/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/scratchpad/xref_%s.pkl'%os.path.basename(img.path)
    if os.path.exists(pk): return pickle.load(open(pk,'rb'))
    calls={}; refs={}
    for a,size in img.secs[('__TEXT','__text')]:
        code=d.read(a,size)
        n=size//4
        words=struct.unpack('<%dI'%n,code)
        adrp={}
        for i,w in enumerate(words):
            pc=a+4*i
            if (w & 0xFC000000)==0x94000000 or (w&0xFC000000)==0x14000000:
                t=pc+sx(w&0x3FFFFFF,26)*4
                calls.setdefault(t,[]).append(pc)
            if (w & 0x9F000000)==0x90000000:
                rd=w&31; immlo=(w>>29)&3; immhi=(w>>5)&0x7FFFF
                imm=sx((immhi<<2)|immlo,21)<<12
                adrp[rd]=((pc&~0xFFF)+imm, i)
            elif (w & 0xFF800000)==0x91000000: # add x imm
                rn=(w>>5)&31; rd=w&31; imm=(w>>10)&0xFFF; sh=(w>>22)&1
                if rn in adrp and i-adrp[rn][1]<64:
                    t=adrp[rn][0]+(imm<<(12 if sh else 0))
                    refs.setdefault(t,[]).append(pc)
            elif (w & 0x3B000000)==0x39000000: # ldr/str unsigned imm
                size_=(w>>30)&3; rn=(w>>5)&31; imm=(w>>10)&0xFFF
                v=(w>>26)&1; opc=(w>>22)&3
                scale=size_
                if v and opc&2: scale=4
                if rn in adrp and i-adrp[rn][1]<64:
                    t=adrp[rn][0]+(imm<<scale)
                    refs.setdefault(t,[]).append(pc)
    r=(calls,refs); pickle.dump(r,open(pk,'wb')); return r
def func_of(img,pc):
    s,e,n=img.func_bounds(pc); return n
if __name__=='__main__':
    img=Img(sys.argv[1]); calls,refs=build(img)
    mode=sys.argv[2]
    if mode=='callers':  # by function name or addr
        for q in sys.argv[3:]:
            tgts=[int(q,16)] if q.startswith('0x') else img.find(q)
            for t in tgts:
                print('== callers of',q,hex(t))
                for pc in calls.get(t,[]): print('  %x %s'%(pc,func_of(img,pc)))
    elif mode=='sel':  # callers of objc stubs with selector
        want=set(sys.argv[3:])
        for t,pcs in calls.items():
            if img.sec(t)=='__text': continue
            r=resolve_stub(t)
            if r and r.startswith('msgSend$') and r[8:] in want:
                print('== %s (stub %x)'%(r,t))
                for pc in pcs: print('  %x %s'%(pc,func_of(img,pc)))
    elif mode=='str':  # refs to strings matching substring
        import re
        pat=sys.argv[3]
        for t,pcs in sorted(refs.items()):
            ds=describe(img,t)
            if ds and re.search(pat,ds):
                print('== %x %s'%(t,ds))
                for pc in pcs: print('  %x %s'%(pc,func_of(img,pc)))
    elif mode=='ext':  # callers of external symbol
        import re
        pat=sys.argv[3]
        for t,pcs in calls.items():
            if img.sec(t)=='__text': continue
            r=resolve_stub(t)
            if r and re.search(pat,r):
                print('== %s (stub %x)'%(r,t))
                for pc in pcs: print('  %x %s'%(pc,func_of(img,pc)))
