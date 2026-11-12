"""Map code addresses of the original dyld shared cache to ObjC methods (read-only).

The local symbols file of 21H461 is LZBITMAP-compressed and not extractable here, so
symbolication uses the ObjC metadata kept in the uncompressed subcaches: class and
metaclass method lists (relative or pointer form) and categories. Pointers in the
cache data carry metadata in their high bits; the low 36 bits are the unslid address.
"""
import bisect, json, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dsc, images

MASK = 0xfffffffff
def u32(va): return struct.unpack('<I', dsc.read(va, 4))[0]
def i32(va): return struct.unpack('<i', dsc.read(va, 4))[0]
def ptr(va): return struct.unpack('<Q', dsc.read(va, 8))[0] & MASK
def cstr(va):
    try: return dsc.read(va, 256).split(b'\0')[0].decode('latin1')
    except KeyError: return '?'

def section(image, seg, sec):
    for n, s, va, sz in images.segs(image):
        if (seg is None or n == seg) and s == sec: return va, sz
    return None

class Mapper:
    def __init__(self, selector_base=None):
        self.base = selector_base
        self.entries = []   # (imp, name)
    def method_list(self, va, owner, meta):
        if not va: return
        try: flags, count = struct.unpack('<II', dsc.read(va, 8))
        except KeyError: return
        entsize = flags & 0xfffc
        if count > 20000 or entsize not in (12, 24): return
        relative = flags & 0x80000000
        for i in range(count):
            e = va + 8 + i * entsize
            try:
                if relative:
                    name_off, _, imp_off = struct.unpack('<iii', dsc.read(e, 12))
                    if flags & 0x40000000:
                        if self.base is None: continue
                        name = cstr(self.base + name_off)
                    else:
                        name = cstr(ptr(e + name_off))
                    imp = e + 8 + imp_off
                else:
                    name = cstr(ptr(e)); imp = ptr(e + 16)
            except KeyError:
                continue
            self.entries.append((imp, ('+[' if meta else '-[') + owner + ' ' + name + ']'))
    def klass(self, cls):
        for meta in (False, True):
            c = ptr(cls) if meta else cls
            if not c: continue
            try:
                ro = ptr(c + 32) & ~7
                name = cstr(ptr(ro + 24)); methods = ptr(ro + 32)
            except KeyError:
                continue
            self.method_list(methods, name, meta)
    def image(self, address):
        cl = section(address, None, '__objc_classlist')
        if cl:
            va, sz = cl
            for i in range(0, sz, 8):
                try: self.klass(ptr(va + i))
                except KeyError: pass
        cat = section(address, None, '__objc_catlist')
        if cat:
            va, sz = cat
            for i in range(0, sz, 8):
                try:
                    c = ptr(va + i); name = cstr(ptr(c)); cls = ptr(c + 8)
                    owner = cstr(ptr((ptr(cls + 32) & ~7) + 24)) if cls else name
                    self.method_list(ptr(c + 16), owner + '(' + name + ')', False)
                    self.method_list(ptr(c + 24), owner + '(' + name + ')', True)
                except KeyError:
                    pass
    def finish(self):
        self.entries.sort(); self.imps = [e[0] for e in self.entries]
    def lookup(self, va):
        i = bisect.bisect_right(self.imps, va) - 1
        if i < 0: return None
        return self.entries[i][1], va - self.imps[i]
