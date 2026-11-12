#!/usr/bin/env python3
"""Minimal reader of the iPadOS 27 dyld shared cache (split arm64e cache) for reverse engineering: maps VM addresses to the cache files,
decodes slide-v5 pointers, resolves branch stubs and objc_msgSend$sel stubs, names exported symbols, and disassembles with capstone.
Usage (as a module): c = Cache(DIR); c.read(addr, n); c.ptr(addr); c.stub(addr) -> description; c.dis(addr, count)."""
import bisect, os, struct, sys
import capstone

class Cache:
    def __init__(self, folder, name='dyld_shared_cache_arm64e'):
        self.folder = folder; self.maps = []   # (start, end, file, fileoff)
        self.files = {}
        paths = sorted(p for p in os.listdir(folder) if p.startswith(name) and not p.endswith('.symbols') and not p.endswith('.map'))
        for p in paths:
            f = open(os.path.join(folder, p), 'rb'); self.files[p] = f
            h = f.read(0x200)
            if not h.startswith(b'dyld_v1'): continue
            moff, mcount = struct.unpack_from('<II', h, 0x10)
            f.seek(moff); data = f.read(32 * mcount)
            for i in range(mcount):
                addr, size, fo, _, _ = struct.unpack_from('<QQQII', data, 32 * i)
                self.maps.append((addr, addr + size, f, fo))
            if p == name:
                self.header = h
                self.base = struct.unpack_from('<Q', h, 0xe0)[0]
                ioff, icount = struct.unpack_from('<II', h, 0x1c0)
                f.seek(ioff); idata = f.read(32 * icount)
                self.images = []
                for i in range(icount):
                    a, _, _, po, _ = struct.unpack_from('<QQQII', idata, 32 * i)
                    f.seek(po); path = f.read(512).split(b'\0')[0].decode()
                    self.images.append((a, path))
        self.maps.sort(key=lambda m: m[0]); self.starts = [m[0] for m in self.maps]
        self.md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM); self.md.detail = False
        self._segs = None; self._exports = {}

    def read(self, addr, n):
        i = bisect.bisect_right(self.starts, addr) - 1
        s, e, f, fo = self.maps[i]
        assert s <= addr < e, hex(addr)
        f.seek(fo + addr - s); return f.read(min(n, e - addr))

    def u64(self, addr): return struct.unpack('<Q', self.read(addr, 8))[0]
    def u32(self, addr): return struct.unpack('<I', self.read(addr, 4))[0]
    def ptr(self, addr):
        raw = self.u64(addr)
        return self.base + (raw & ((1 << 34) - 1)) if raw else 0
    def cstr(self, addr): return self.read(addr, 256).split(b'\0')[0].decode(errors='replace')

    def segments(self):
        if self._segs is None:
            self._segs = []
            for a, path in self.images:
                h = self.read(a, 0x8000)
                ncmds = struct.unpack_from('<I', h, 16)[0]; off = 32
                for _ in range(ncmds):
                    cmd, size = struct.unpack_from('<II', h, off)
                    if cmd == 0x19:
                        seg = h[off + 8:off + 24].rstrip(b'\0').decode(); vm, vs = struct.unpack_from('<QQ', h, off + 24)
                        self._segs.append((vm, vm + vs, path, seg, a))
                    off += size
            self._segs.sort()
        return self._segs

    def image_of(self, addr):
        for s, e, path, seg, a in self.segments():
            if s <= addr < e: return path, seg, a
        return None, None, None

    def exports(self, image_addr):
        if image_addr in self._exports: return self._exports[image_addr]
        h = self.read(image_addr, 0x8000)
        ncmds = struct.unpack_from('<I', h, 16)[0]; off = 32; linkedit = None; trie = None
        for _ in range(ncmds):
            cmd, size = struct.unpack_from('<II', h, off)
            if cmd == 0x19 and h[off + 8:off + 24].rstrip(b'\0') == b'__LINKEDIT':
                vm, vs, fo, fs = struct.unpack_from('<QQQQ', h, off + 24); linkedit = (vm, fo)
            if cmd == 0x80000033: trie = struct.unpack_from('<II', h, off + 8)
            if cmd in (0x22, 0x80000022): trie = struct.unpack_from('<II', h, off + 40)
            off += size
        out = {}
        if linkedit and trie and trie[1]:
            data = self.read(linkedit[0] + trie[0] - linkedit[1], trie[1])
            def uleb(p):
                r = s = 0
                while True:
                    b = data[p]; p += 1; r |= (b & 0x7f) << s; s += 7
                    if b < 0x80: return r, p
            stack = [(0, '')]
            while stack:
                node, prefix = stack.pop()
                size, p = uleb(node)
                if size:
                    flags, q = uleb(p)
                    if not flags & 8:
                        o, q = uleb(q); out[image_addr + o] = prefix
                p += size; n = data[p]; p += 1
                for _ in range(n):
                    e = data.index(b'\0', p); label = data[p:e].decode(errors='replace'); p = e + 1
                    child, p = uleb(p); stack.append((child, prefix + label))
        self._exports[image_addr] = out
        return out

    def name(self, addr):
        path, seg, a = self.image_of(addr)
        if not path: return hex(addr)
        ex = self.exports(a)
        if addr in ex: return ex[addr] + ' (' + os.path.basename(path) + ')'
        best = max((k for k in ex if k <= addr), default=None)
        return (ex[best] + '+%#x' % (addr - best) if best else hex(addr)) + ' (' + os.path.basename(path) + ' ' + seg + ')'

    def dis(self, addr, count=20):
        code = self.read(addr, 4 * count)
        return list(self.md.disasm(code, addr))

    def stub(self, addr):
        """What a branch target in a stub island does: objc_msgSend$sel, or a GOT jump to a named function."""
        ins = self.dis(addr, 8); regs = {}; sel = None
        for i in ins:
            ops = i.op_str.replace('#', '').split(', ')
            if i.mnemonic == 'adrp': regs[ops[0]] = int(ops[1], 16)
            elif i.mnemonic == 'add' and len(ops) == 3 and ops[1] in regs:
                regs[ops[0]] = regs[ops[1]] + int(ops[2], 16)
                if ops[0] == 'x1': sel = self.cstr(regs['x1'])
            elif i.mnemonic == 'ldr' and '[' in i.op_str:
                base = ops[1].strip('['); disp = int(ops[2].strip(']'), 16) if len(ops) > 2 else 0
                if base in regs:
                    slot = regs[base] + disp
                    if ops[0] == 'x1': sel = self.cstr(self.ptr(slot))
                    regs[ops[0]] = self.ptr(slot)
            elif i.mnemonic in ('br', 'braa', 'brab', 'braaz', 'brabz', 'b'):
                target = regs.get(i.op_str.split(',')[0]) if i.mnemonic != 'b' else int(i.op_str.replace('#', ''), 16)
                return ('objc_msgSend$' + sel) if sel else ('-> ' + (self.name(target) if target else '?'))
        return '?'

if __name__ == '__main__':
    c = Cache(sys.argv[1])
    for a in sys.argv[2:]: print(a, c.stub(int(a, 16)))

def local_symbols(cache, image_substr, pattern=None):
    """Local (non-exported) symbols of the images whose path contains image_substr, from the .symbols file: [(addr, name)]."""
    import re
    f = open(os.path.join(cache.folder, 'dyld_shared_cache_arm64e.symbols'), 'rb')
    h = f.read(0x200)
    lo, ls = struct.unpack_from('<QQ', h, 0x48)
    f.seek(lo); info = f.read(24)
    nlo, nlc, so, ss, eo, ec = struct.unpack_from('<IIIIII', info)
    f.seek(lo + eo); entries = f.read(16 * ec)
    want = [(a - cache.base, p) for a, p in cache.images if image_substr in p]
    out = []
    for i in range(ec):
        doff, start, count = struct.unpack_from('<QII', entries, 16 * i)
        for off, path in want:
            if doff != off: continue
            f.seek(lo + nlo + 16 * start); nl = f.read(16 * count)
            f.seek(lo + so); strings = None
            for k in range(count):
                strx, typ, sect, desc, value = struct.unpack_from('<IBBHQ', nl, 16 * k)
                f.seek(lo + so + strx); name = f.read(200).split(b'\0')[0].decode(errors='replace')
                if pattern is None or re.search(pattern, name): out.append((value, name))
    return sorted(out)
