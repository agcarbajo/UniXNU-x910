#!/usr/bin/env python3
"""Base GPU addon with a rebuilt NativeAdrenoMetal.bundle swapped in place (metal1's file order and modes; libvulkan stays 0755).
gl3/gpud3 (2026-11-07): the same bundle added with addon-add-dir (its files moved to the end of the addon, libvulkan 0644) left the boot
with no IOAcceleratorES service at all; swapped in place (gl4) the device, OpenGL ES and Core Image GL all worked.
Usage: inplace_base.py BUNDLE_DIR OUT_DIR   (writes OUT_DIR/kernel.macho.gpuaddon and metal1's trust cache as OUT_DIR/kernel.macho.trustcache)"""
import os, shutil, struct, sys, zlib
P = os.path.expanduser('~/x910-build/27/x910-payload')
bundle, out = sys.argv[1], sys.argv[2]
src = open(P + '/metal1/kernel.macho.gpuaddon', 'rb').read()
assert src[:8] == b'NGPUADD2'
n = struct.unpack_from('<I', src, 8)[0]; at = 24; files = []
for _ in range(n):
    plen, mode, size, packed = struct.unpack_from('<IIQQ', src, at); at += 24
    name = src[at:at + plen - 1].decode(); at += (plen + 7) & ~7
    body = zlib.decompress(src[at:at + packed]); at += (packed + 7) & ~7
    files.append([name, mode, body])
prefix = 'addons/NativeAdrenoMetal.bundle/'
wanted = {prefix + r: os.path.join(bundle, r) for r in ('Info.plist', 'NativeAdrenoMetal', '_CodeSignature/CodeResources', 'gpu-build.json',
                                                        'libvulkan_freedreno.dylib')}
done = set()
for f in files:
    if f[0] in wanted:
        f[2] = open(wanted[f[0]], 'rb').read(); done.add(f[0])
assert done == set(wanted), set(wanted) - done
extra = [os.path.relpath(os.path.join(d, x), bundle) for d, _, xs in os.walk(bundle) for x in xs]
assert sorted(prefix + e for e in extra) == sorted(wanted), extra
pad = lambda b: b + bytes(-len(b) % 8)
blob = b''
for name, mode, body in files:
    raw = name.encode() + b'\0'; packed = zlib.compress(body, 9)
    blob += struct.pack('<IIQQ', len(raw), mode, len(body), len(packed)) + pad(raw) + pad(packed)
os.makedirs(out, exist_ok=True)
open(os.path.join(out, 'kernel.macho.gpuaddon'), 'wb').write(b'NGPUADD2' + struct.pack('<IIQ', len(files), 0, 24 + len(blob)) + blob)
shutil.copyfile(P + '/metal1/kernel.macho.trustcache', os.path.join(out, 'kernel.macho.trustcache'))
print('base', out, [(f[0], oct(f[1]), len(f[2])) for f in files])
