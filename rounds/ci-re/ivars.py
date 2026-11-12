import sys
from cbdis import *
img=Img('/System/Library/PrivateFrameworks/CoreBrightness.framework/CoreBrightness')
# class list
cl=img.secs[('__DATA_CONST','__objc_classlist')][0]
want=set(sys.argv[1:])
for i in range(cl[1]//8):
    c=d.ptr(cl[0]+8*i); n=classname(c)
    if n not in want: continue
    ro=d.ptr(c+0x20)&~7
    iv=d.ptr(ro+0x30)
    print('== %s ro=%x ivars=%x'%(n,ro,iv or 0))
    if not iv: continue
    es,cnt=struct.unpack('<II',d.read(iv,8))
    for j in range(cnt):
        e=iv+8+j*es
        op=d.ptr(e); nm=d.cstr(d.ptr(e+8)); ty=d.cstr(d.ptr(e+16))
        print('  ivarref %x off=0x%x %s %s'%(op, d.u32(op), nm, ty))
