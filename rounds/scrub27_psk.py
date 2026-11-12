"""Scrub the owner's Wi-Fi passphrase from the persisted iPadOS 27 Data page store (write-through SHNGDATA, no per-page checksums).
Only the bytes inside psk="..." of a wpa_supplicant.conf page are overwritten with 'x'; the page is read back. Usage: scrub27_psk.py [--write]"""
import binascii, re, struct, sys
sys.path.insert(0, '/Volumes/DATA/Proyectos/x910/iPad OS/tools')
import x910_remote_adb as remote
FIRST = 224681984
def read(start, count):
    assert FIRST <= start and 0 < count <= 1024
    data = remote.exec_out('dd', 'if=/dev/block/sda', 'bs=4096', 'skip=' + str(start), 'count=' + str(count))
    if len(data) != count * 4096: raise RuntimeError('Short device read')
    return data
assert remote.shell('getprop ro.twrp.version').strip()
header = read(FIRST, 1)
assert header[:8] == b'SHNGDATA' and struct.unpack_from('<I', header, 60)[0] == binascii.crc32(header[:60])
pages = struct.unpack_from('<I', header, 16)[0]; bb = (pages + 32767) // 32768
bits = read(FIRST + 1, bb)
idx = [i for i in range(pages) if bits[i >> 3] >> (i & 7) & 1]
rx = re.compile(rb'ssid="[^"\n]+"\n\tpsk="([^"\n]{8,63})"')
targets = []; pos = 0
while pos < len(idx):
    end = pos + 1
    while end < len(idx) and end - pos < 1024 and idx[end] == idx[end - 1] + 1: end += 1
    data = read(FIRST + 1 + bb + idx[pos], end - pos)
    for m in rx.finditer(data):
        if set(m.group(1)) == {ord('x')}: continue
        page = idx[pos] + m.start(1) // 4096
        if m.start(1) // 4096 != (m.end(1) - 1) // 4096: print('psk spans two pages at', page); continue
        targets.append((page, m.start(1) % 4096, m.end(1) - m.start(1)))
    pos = end
print(len(idx), 'present pages;', len(targets), 'passphrase copies')
if '--write' not in sys.argv or not targets: sys.exit(0)
for page, off, n in targets:
    lba = FIRST + 1 + bb + page
    data = bytearray(read(lba, 1)); data[off:off + n] = b'x' * n
    import subprocess, tempfile, os
    with tempfile.NamedTemporaryFile(delete=False) as f: f.write(bytes(data)); local = f.name
    subprocess.run(['adb', '-s', remote.SERIAL, 'push', local, '/tmp/x910-page.bin'], check=True, capture_output=True)
    os.unlink(local)
    out = remote.shell(f'test "$(stat -c %s /tmp/x910-page.bin)" = 4096 && dd if=/tmp/x910-page.bin of=/dev/block/sda bs=4096 seek={lba} count=1 conv=notrunc 2>&1 && sync && rm -f /tmp/x910-page.bin && echo WROTE')
    back = read(lba, 1)
    print('page', page, 'scrubbed and read back' if back == bytes(data) and 'WROTE' in out else 'NOT SCRUBBED: ' + out[-200:])
