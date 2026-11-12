"""Read-only scan of the persisted iPadOS 27 Data page store for text patterns, with context (scan27_str.py's walk).
Usage: scan27_ctx.py BYTES MAXHITS PATTERN [PATTERN...]   (prints up to MAXHITS distinct hits, BYTES bytes from each match; never writes)"""
import binascii, re, struct, sys
sys.path.insert(0, '/Volumes/DATA/Proyectos/x910/iPad OS/tools')
import x910_remote_adb as remote
FIRST = 224681984
def read(start, count):
    assert FIRST <= start and 0 < count <= 1024
    data = remote.exec_out('dd', 'if=/dev/block/sda', 'bs=4096', 'skip=' + str(start), 'count=' + str(count))
    if len(data) != count * 4096: raise RuntimeError('Short device read')
    return data
size, most = int(sys.argv[1]), int(sys.argv[2])
assert remote.shell('getprop ro.twrp.version').strip()
header = read(FIRST, 1)
assert header[:8] == b'SHNGDATA' and struct.unpack_from('<I', header, 60)[0] == binascii.crc32(header[:60])
pages = struct.unpack_from('<I', header, 16)[0]; bb = (pages + 32767) // 32768
bits = read(FIRST + 1, bb)
idx = [i for i in range(pages) if bits[i >> 3] >> (i & 7) & 1]
pattern = re.compile(b'|'.join(re.escape(p.encode()) for p in sys.argv[3:]))
hits = {}; pos = 0
while pos < len(idx):
    end = pos + 1
    while end < len(idx) and end - pos < 1024 and idx[end] == idx[end - 1] + 1: end += 1
    data = read(FIRST + 1 + bb + idx[pos], end - pos)
    for m in pattern.finditer(data):
        text = data[m.start():m.start() + size].split(b'\0')[0].decode('latin1', 'replace')
        hits.setdefault(text, idx[pos] + m.start() // 4096)
    pos = end
print(len(idx), 'present pages;', len(hits), 'distinct hits')
for text, page in sorted(hits.items(), key=lambda kv: kv[1])[-most:]: print('@@', page, repr(text))
