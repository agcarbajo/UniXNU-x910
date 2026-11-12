#!/usr/bin/env python3
"""iris2: an H.264 Annex B elementary stream (x264 with aud=1: every access unit starts with an access unit delimiter NAL, type 9)
to the X9AU test format of the helper's `irisdec`: "X9AU", u32 codec (1 = H.264), u32 width, u32 height, then per access unit
u32 bytes, u64 timestamp (ns, here the decode index times the frame time), the bytes with their start codes.
Usage: make_x9au.py IN.h264 WIDTH HEIGHT FPS OUT.x9au"""
import struct, sys
src, w, h, fps, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
d = open(src, 'rb').read()
starts, i = [], 0
while True:
    i = d.find(b'\x00\x00\x01', i)
    if i < 0: break
    s = i - 1 if i > 0 and d[i - 1] == 0 else i          # 4-byte start code
    starts.append((s, d[i + 3] & 0x1f))
    i += 3
cuts = [s for s, t in starts if t == 9]
assert cuts and cuts[0] == 0, 'the stream must start with an access unit delimiter (x264 aud=1)'
cuts.append(len(d))
with open(out, 'wb') as f:
    f.write(b'X9AU' + struct.pack('<3I', 1, w, h))
    for n in range(len(cuts) - 1):
        au = d[cuts[n]:cuts[n + 1]]
        f.write(struct.pack('<IQ', len(au), int(n * 1e9 / fps)) + au)
print(f'{out}: {len(cuts) - 1} access units, {len(d)} bytes, largest {max(cuts[n + 1] - cuts[n] for n in range(len(cuts) - 1))}')
