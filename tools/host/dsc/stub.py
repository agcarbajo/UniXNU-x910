"""Resolve dyld cache branch stubs (adrp x16/ldr x16/br, or objc_msgSend selector stubs). Read-only."""
import os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
args = sys.argv[1:]
if not os.path.isdir(os.path.join(ROOT, 'artifacts')) or __name__ == '__main__':
    pass
sys.argv = [sys.argv[0], os.path.join(ROOT, 'artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld')]
sys.path.insert(0, HERE)
import dsc, dis, images, sel, objcmap

def resolve(va):
    lines = dis.dis(va, 16)
    page = {}
    for l in lines:
        m = re.search(r'adrp\s+(x1|x16|x17),.*page (\w+)', l)
        if m: page[m.group(1)] = int(m.group(2), 16)
        m = re.search(r'ldr\s+x1, \[x1, #(\d+)\]', l)
        if m and 'x1' in page:
            return 'objc_msgSend ' + sel.cstr(objcmap.ptr(page['x1'] + int(m.group(1))))
        m = re.search(r'(?:ldr|add)\s+x16, x16, #(\d+)|ldr\s+x16, \[x16, #(\d+)\]', l)
        if m and 'x16' in page:
            off = int(m.group(1) or m.group(2))
            target = objcmap.ptr(page['x16'] + off) if m.group(2) else page['x16'] + off
            base, path = images.which(target)
            return '%s %s+%s' % (hex(target), path.split('/')[-1], hex(target - base))
    return ' | '.join(lines)

if __name__ == '__main__':
    for a in args:
        print(a, resolve(int(a, 16)))
