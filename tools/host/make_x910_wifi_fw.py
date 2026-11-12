"""Build the X910 WiFi firmware container (EFI/UniXNU/X910/wifi-fw.wfw) read by WifiProbe.cpp.

Format (ci/wifi/WifiProbe.cpp): 'WFW1', u32 count, then count entries of name[24] + u32 offset + u32 size,
all in the first 4 KiB block; every file starts on a 4 KiB boundary. Proprietary inputs stay local (never pushed).
Usage: make_x910_wifi_fw.py OUT.wfw name=path [name=path ...]
Writes OUT.wfw and OUT.wfw.json (name, size, sha256, source of every entry) and re-parses the result.
"""
import hashlib, json, struct, sys
from pathlib import Path

out = Path(sys.argv[1])
entries = []
for arg in sys.argv[2:]:
    name, path = arg.split('=', 1)
    if len(name.encode()) >= 24 or not name:
        raise SystemExit('bad name ' + name)
    data = Path(path).read_bytes()
    entries.append((name, data, path))
if not entries or 8 + 32 * len(entries) > 4096:
    raise SystemExit('need 1..127 entries')
blob = bytearray(4096)
blob[0:4] = b'WFW1'
struct.pack_into('<I', blob, 4, len(entries))
record = []
offset = 4096
body = bytearray()
for i, (name, data, path) in enumerate(entries):
    struct.pack_into('<24sII', blob, 8 + 32 * i, name.encode(), offset, len(data))
    body += data + bytes((-len(data)) % 4096)
    record.append(dict(name=name, offset=offset, size=len(data), sha256=hashlib.sha256(data).hexdigest(), source=path))
    offset += len(data) + (-len(data)) % 4096
final = bytes(blob) + bytes(body)
# Re-parse exactly as the kernel does.
assert final[:4] == b'WFW1' and struct.unpack_from('<I', final, 4)[0] == len(entries)
for i, r in enumerate(record):
    n, off, size = struct.unpack_from('<24sII', final, 8 + 32 * i)
    assert n.rstrip(b'\0').decode() == r['name'] and off == r['offset'] and not off & 4095
    assert hashlib.sha256(final[off:off + size]).hexdigest() == r['sha256']
out.write_bytes(final)
meta = dict(sha256=hashlib.sha256(final).hexdigest(), size=len(final), entries=record)
Path(str(out) + '.json').write_text(json.dumps(meta, indent=2) + '\n')
print(json.dumps(meta, indent=2))
