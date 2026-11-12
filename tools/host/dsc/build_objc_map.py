"""Build artifacts/.tmp/objc-imp-map.json from the original cache (read-only).

The relative method lists use selector offsets from one shared base. The base is
derived from a known pair: the FBSDisplayMode initializer IMP 0x19f3d0500 and its
selector string, then every image's classes and categories are walked.
"""
import json, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CACHE = os.path.join(ROOT, 'artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld')
sys.argv = [sys.argv[0], CACHE]
sys.path.insert(0, HERE)
import dsc, images, objcmap

def known_name_offset():
    cl = objcmap.section(0x19f3c1000, None, '__objc_classlist')
    for i in range(0, cl[1], 8):
        try:
            c = objcmap.ptr(cl[0] + i)
            for cc in (c, objcmap.ptr(c)):
                ml = objcmap.ptr((objcmap.ptr(cc + 32) & ~7) + 32)
                if not ml: continue
                fl, cnt = struct.unpack("<II", dsc.read(ml, 8))
                if cnt > 20000 or fl & 0xfffc != 12: continue
                for k in range(cnt):
                    e = ml + 8 + k * 12
                    no, to, io = struct.unpack('<iii', dsc.read(e, 12))
                    if e + 8 + io == 0x19f3d0500: return no
        except KeyError:
            pass

def find_string(text):
    pat = b'\0' + text + b'\0'
    for va, sz, off, ip, f in dsc.maps:
        b = dsc._map(f)
        i = b.find(pat, off, off + sz)
        if i >= 0: return va + i + 1 - off

t0 = time.time()
no = known_name_offset(); print('name offset', no, flush=True)
s = find_string(b'_initWithWidth:height:preferredScale:scaleOverride:refreshRate:gamut:hdr:rotation:virtual:validityCheck:')
print('selector string', hex(s), 'base', hex(s - no), round(time.time() - t0), flush=True)
m = objcmap.Mapper(s - no)
for address, path in images.imgs:
    try: m.image(address)
    except Exception as x: print('skip', path, x, flush=True)
m.finish()
out = os.path.join(ROOT, 'artifacts/.tmp/objc-imp-map.json')
json.dump(dict(selector_base=s - no, entries=m.entries), open(out, 'w'))
print('entries', len(m.entries), 'check', m.lookup(0x19f3d0744), round(time.time() - t0), flush=True)
