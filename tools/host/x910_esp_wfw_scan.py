"""Read-only: pull the X910 ESP (sda36) raw and list every 'WFW1' container header the kernel's scan could pick.

The kernel (ci/x910-native-ufs-return.py, native_ufs_part_find "oops") takes the FIRST 4 KiB-aligned block holding a sane
WFW1 header in the raw partition, so stale copies left in free FAT clusters shadow a newer file. Usage:
  x910_esp_wfw_scan.py [expected-sha256]   -> exit 0 only if exactly one sane header exists and its data hashes to the
                                              expected container (when given).
"""
import hashlib, struct, subprocess, sys, tempfile
from pathlib import Path
import x910_remote_adb as remote

expected = sys.argv[1] if len(sys.argv) > 1 else None
img = Path(tempfile.mkdtemp()) / 'esp.img'
# remote.exec_out runs dd through a wrapper that discards stderr, so dd's record counts do not end up in the image.
img.write_bytes(remote.exec_out('dd', 'if=/dev/block/sda36', 'bs=4194304', timeout=600))
data = img.read_bytes()
if len(data) % 4096:
    raise SystemExit(f'unexpected ESP image size {len(data)}')
print('esp bytes', len(data))
hits = []
for at in range(0, len(data) - 4096 + 1, 4096):
    if data[at:at + 4] != b'WFW1':
        continue
    count = struct.unpack_from('<I', data, at + 4)[0]
    if not 1 <= count <= 16:
        continue
    end, sane = 0, True
    for i in range(count):
        e = data[at + 8 + 32 * i: at + 40 + 32 * i]
        off, size = struct.unpack_from('<II', e, 24)
        if not e[0] or off & 4095 or not size:
            sane = False
        end = max(end, off + size)
    if not sane:
        continue
    blob = data[at:at + ((end + 4095) // 4096) * 4096]
    names = [data[at + 8 + 32 * i: at + 32 + 32 * i].rstrip(b'\0').decode('ascii', 'replace') for i in range(count)]
    hits.append((at // 4096, count, hashlib.sha256(blob).hexdigest(), names))
for block, count, digest, names in hits:
    print(f'block {block} entries {count} sha256 {digest} {names}')
img.unlink()
ok = len(hits) == 1 and (expected is None or hits[0][2] == expected)
print('OK' if ok else 'NOT OK')
sys.exit(0 if ok else 1)
