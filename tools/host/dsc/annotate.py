"""Annotated disassembly of an original dyld cache function (read-only).

Usage: annotate.py START_HEX [LENGTH] [--until-ret N]
Resolves adrp+add/ldr targets to C strings, CFStrings and selector references, and
bl/b targets to stub destinations (image+offset or objc_msgSend selector).
"""
import os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
args = sys.argv[1:]
start = int(args[0], 16)
length = int(args[1], 0) if len(args) > 1 and not args[1].startswith('--') else 0x400
sys.argv = [sys.argv[0], os.path.join(ROOT, 'artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld')]
sys.path.insert(0, HERE)
import dsc, dis, images, sel, objcmap
import stub as stubmod

MASK = 0xfffffffff
cache = {}
def describe(addr):
    if addr in cache: return cache[addr]
    out = ''
    try:
        raw = dsc.read(addr, 32)
        isa, flags, p, n = struct.unpack('<4Q', raw)
        if flags & 0xffffffff in (0x7c8, 0x7d0) and 0 < n < 4096:
            out = 'CF"%s"' % sel.cstr(p & MASK)[:80]
        else:
            s = raw.split(b'\0')[0]
            if len(s) >= 4 and all(32 <= c < 127 for c in s):
                out = '"%s"' % sel.cstr(addr)[:80]
            else:
                q = struct.unpack('<Q', raw[:8])[0] & MASK
                if 0x180000000 <= q < 0x300000000:
                    t = sel.cstr(q)
                    if len(t) >= 3 and all(32 <= ord(c) < 127 for c in t[:20]):
                        out = '&"%s"' % t[:80]
    except Exception:
        pass
    cache[addr] = out
    return out

def target(addr):
    if addr in cache: return cache[addr]
    try:
        base, path = images.which(addr)
        name = path.split('/')[-1]
        r = ''
        if 'stubs' in str([s for s in images.segs(base) if s[2] <= addr < s[2] + s[3]]) or True:
            first = struct.unpack('<I', dsc.read(addr, 4))[0]
            if first & 0x9f000000 == 0x90000000:
                r = stubmod.resolve(addr)
        cache[addr] = r or ('%s+%s' % (name, hex(addr - base)))
    except Exception as x:
        cache[addr] = '?'
    return cache[addr]

lines = dis.dis(start, length)
regs = {}
for l in lines:
    note = ''
    m = re.match(r'(\w+): adrp\s+(x\d+),.*page (\w+)', l)
    if m: regs[m.group(2)] = int(m.group(3), 16)
    m = re.match(r'\w+: (?:add)\s+(x\d+), (x\d+), #(\d+)$', l)
    if m and m.group(2) in regs:
        a = regs[m.group(2)] + int(m.group(3)); regs[m.group(1)] = a; note = describe(a)
    m = re.match(r'\w+: ldr\s+(x\d+), \[(x\d+), #(\d+)\]$', l)
    if m and m.group(2) in regs:
        a = regs[m.group(2)] + int(m.group(3))
        try:
            v = struct.unpack('<Q', dsc.read(a, 8))[0] & MASK
            note = describe(v) or ('[%s]=%s' % (hex(a), hex(v)))
        except Exception:
            pass
    m = re.search(r'\b(bl|b)\s+#-?\d+\s+-> (\w+)', l)
    if m and m.group(1) == 'bl':
        note = target(int(m.group(2), 16))
    print(l + ('    ; ' + note if note else ''))
