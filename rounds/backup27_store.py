"""Read-only backup of the persisted iPadOS 27 Data page store (SHNGDATA at LBA 224681984): header, presence bitmap and every present
page, written at their own offsets into a sparse image of the whole region (OUT), plus OUT.json (header hash, page count, sha256 of
every 1024-page run read). Never writes a device block. Usage: backup27_store.py OUT"""
import binascii, hashlib, json, struct, sys, time
sys.path.insert(0, '/Volumes/DATA/Proyectos/x910/iPad OS/tools')
import x910_remote_adb as remote
FIRST = 224681984
out = sys.argv[1]
def read(start, count):
    assert FIRST <= start and 0 < count <= 1024
    # A read over USB sometimes comes back short (adb); read it again, up to 5 times.
    for attempt in range(5):
        data = remote.exec_out('dd', 'if=/dev/block/sda', 'bs=4096', 'skip=' + str(start), 'count=' + str(count))
        if len(data) == count * 4096: return data
        time.sleep(1 + attempt)
    raise RuntimeError('Short device read')
assert remote.shell('getprop ro.twrp.version').strip()
assert 'SM-X910' in remote.shell('cat /proc/cmdline')
header = read(FIRST, 1)
assert header[:8] == b'SHNGDATA' and struct.unpack_from('<I', header, 60)[0] == binascii.crc32(header[:60])
pages = struct.unpack_from('<I', header, 16)[0]; bb = (pages + 32767) // 32768
bits = b''.join(read(FIRST + 1 + i, min(1024, bb - i)) for i in range(0, bb, 1024))
idx = [i for i in range(pages) if bits[i >> 3] >> (i & 7) & 1]
runs = []; t0 = time.time()
with open(out, 'wb') as f:
    f.truncate((1 + bb + pages) * 4096)
    f.seek(0); f.write(header); f.write(bits)
    pos = 0
    while pos < len(idx):
        end = pos + 1
        while end < len(idx) and end - pos < 1024 and idx[end] == idx[end - 1] + 1: end += 1
        data = read(FIRST + 1 + bb + idx[pos], end - pos)
        f.seek((1 + bb + idx[pos]) * 4096); f.write(data)
        runs.append([idx[pos], end - pos, hashlib.sha256(data).hexdigest()[:16]])
        pos = end
json.dump(dict(first_lba=FIRST, pages=pages, bitmap_blocks=bb, present=len(idx), header_sha256=hashlib.sha256(header + bits).hexdigest(),
               runs=len(runs), seconds=round(time.time() - t0), run_hashes=runs), open(out + '.json', 'w'))
print('backup', out, 'present', len(idx), 'runs', len(runs), 'seconds', round(time.time() - t0))
