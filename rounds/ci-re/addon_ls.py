import sys, zlib, struct
from pathlib import Path
def read(path):
    data = Path(path).read_bytes(); assert data[:8] == b'NGPUADD2'
    count = struct.unpack_from('<I', data, 8)[0]; at, files = 24, []
    for _ in range(count):
        plen, mode, size, packed = struct.unpack_from('<IIQQ', data, at); at += 24
        name = data[at:at + plen - 1].decode(); at += (plen + 7) & ~7
        files.append((name, mode, at, packed, size)); at += (packed + 7) & ~7
    return data, files
data, files = read(sys.argv[1])
pat=[p.encode() for p in sys.argv[2:]]
for n, m, at, packed, size in files:
    hit=''
    if pat:
        try: body=zlib.decompress(data[at:at+packed])
        except Exception: body=b''
        hits=[p.decode() for p in pat if p in body]
        if not hits: continue
        hit=' '.join(hits)
    print('%-90s %10d %s'%(n,size,hit))
