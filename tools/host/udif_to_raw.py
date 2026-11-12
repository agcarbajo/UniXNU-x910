"""Expand an Apple UDIF disk image (.dmg) to the raw whole-disk bytes, as `hdiutil attach -nomount` exposes them.

This replaces the macOS step of UniXNU's userdata builder on Linux. Every blkx chunk is checked against its declared
sector range, the result must cover the image's declared sector count exactly, and the raw SHA-256 is printed so it can
be compared with an independently known digest. A raw (non-UDIF) image is refused instead of being copied blindly.
"""
import argparse
import bz2
import hashlib
import json
import plistlib
import struct
import sys
import zlib
from pathlib import Path

SECTOR = 512
KOLY = struct.Struct('>4sIIIQQQQQII16sII128sQQ120sII128sIQ')   # first 500 bytes of the 512-byte UDIF trailer


def lzfse_decode(data):
    import lzfse
    return lzfse.decompress(data)


def lzma_decode(data):
    import lzma
    return lzma.decompress(data)


DECODERS = {0x80000005: zlib.decompress, 0x80000006: bz2.decompress, 0x80000007: lzfse_decode,
            0x80000008: lzma_decode}


def trailer(image):
    with image.open('rb') as f:
        f.seek(-512, 2)
        raw = f.read(512)
    if raw[:4] != b'koly':
        raise SystemExit(f'{image} has no UDIF trailer; refusing to treat it as a UDIF image')
    fields = KOLY.unpack_from(raw)          # the last 12 trailer bytes are reserved
    return {'xml_offset': fields[15], 'xml_length': fields[16], 'sector_count': fields[22]}


def chunks(image, info):
    with image.open('rb') as f:
        f.seek(info['xml_offset'])
        plist = plistlib.loads(f.read(info['xml_length']))
    for block in plist['resource-fork']['blkx']:
        data = block['Data']
        if data[:4] != b'mish':
            raise SystemExit('blkx entry without mish header')
        first_sector, = struct.unpack_from('>Q', data, 8)
        data_start, = struct.unpack_from('>Q', data, 24)
        count, = struct.unpack_from('>I', data, 200)
        for index in range(count):
            kind, _, sector, sectors, offset, length = struct.unpack_from('>IIQQQQ', data, 204 + 40 * index)
            if kind == 0xffffffff:          # terminator
                continue
            if kind == 0x7ffffffe:          # comment
                continue
            yield kind, first_sector + sector, sectors, data_start + offset, length


def expand(image, output):
    info = trailer(image)
    total = info['sector_count'] * SECTOR
    covered = 0
    digest_input = []
    pieces = sorted(chunks(image, info), key=lambda c: c[1])
    with image.open('rb') as src, output.open('wb') as dst:
        dst.truncate(total)
        cursor = 0
        for kind, sector, sectors, offset, length in pieces:
            start, size = sector * SECTOR, sectors * SECTOR
            if start != cursor:
                raise SystemExit(f'chunk gap/overlap at sector {sector}')
            if kind in (0, 2):              # zero fill / ignored: already zero in the truncated file
                data = None
            elif kind == 1:
                src.seek(offset)
                data = src.read(length)
            elif kind in DECODERS:
                src.seek(offset)
                data = DECODERS[kind](src.read(length))
            else:
                raise SystemExit(f'unsupported UDIF chunk type {kind:#x}')
            if data is not None:
                if len(data) != size:
                    raise SystemExit(f'chunk at sector {sector} expands to {len(data)} bytes, expected {size}')
                dst.seek(start)
                dst.write(data)
            cursor = start + size
            covered += size
        if cursor != total or covered != total:
            raise SystemExit(f'chunks cover {covered} of {total} bytes')
    digest = hashlib.sha256()
    with output.open('rb') as f:
        while block := f.read(8 << 20):
            digest.update(block)
    return {'source': str(image), 'raw': str(output), 'raw_bytes': total, 'raw_sha256': digest.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--expect-sha256')
    args = parser.parse_args()
    result = expand(args.image, args.output)
    result['matches_expected'] = args.expect_sha256 is None or result['raw_sha256'] == args.expect_sha256
    args.output.with_suffix(args.output.suffix + '.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    if not result['matches_expected']:
        sys.exit(1)


if __name__ == '__main__':
    main()
