"""List the APFS volume superblocks (APSB) of a raw container/disk image: volume UUID and name. Read-only."""
import sys, uuid
from pathlib import Path
seen = {}
with Path(sys.argv[1]).open('rb') as f:
    index = 0
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 1 << 62
    while index < limit:
        block = f.read(4096)
        if len(block) < 4096:
            break
        if block[32:36] == b'APSB':
            vol = str(uuid.UUID(bytes=block[0xF0:0x100])).upper()
            name = block[0x2C0:0x2C0 + 256].split(b'\0', 1)[0].decode(errors='replace')
            seen.setdefault((vol, name), index)
        index += 1
for (vol, name), at in seen.items():
    print(vol, repr(name), 'first block', at)
