"""Find byte strings in the original dyld cache and print address, image and context. Read-only.

Usage: findstr.py [--max N] STRING...
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
args = sys.argv[1:]
limit = 40
if args[:1] == ['--max']:
    limit = int(args[1]); args = args[2:]
sys.argv = [sys.argv[0], os.path.join(ROOT, 'artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld')]
sys.path.insert(0, HERE)
import dsc, images
for text in args:
    pat = text.encode()
    shown = 0
    for va, sz, off, ip, f in dsc.maps:
        b = dsc._map(f)
        i = b.find(pat, off, off + sz)
        while i >= 0 and shown < limit:
            addr = va + i - off
            base, path = images.which(addr)
            ctx = b[max(off, i - 60):i + len(pat) + 60].replace(b'\0', b'|').decode('latin1')
            print(text, hex(addr), path.split('/')[-1], '|', ctx)
            shown += 1
            i = b.find(pat, i + 1, off + sz)
