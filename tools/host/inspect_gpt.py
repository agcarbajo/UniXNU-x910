#!/usr/bin/env python3
"""Read-only GPT audit from a regular disk image or captured head/tail regions."""
import argparse
import binascii
import json
from pathlib import Path
import stat
import struct
import uuid

MAX_ARRAY_BYTES = 16 * 1024 * 1024

class Capture:
    def __init__(self, total, regions):
        self.total = total
        self.regions = regions

    def read(self, offset, size):
        if offset < 0 or size < 0 or offset + size > self.total:
            raise ValueError('read outside LUN capacity')
        for start, data in self.regions:
            if start <= offset and offset + size <= start + len(data):
                return bytes(data[offset-start:offset-start+size])
        raise ValueError('requested metadata is outside the captured head/tail')

def header(read, total, block, lba):
    result = {'lba': lba, 'valid': False, 'errors': []}
    try:
        raw = read(lba * block, block)
        if raw[:8] != b'EFI PART':
            raise ValueError('missing EFI PART signature')
        revision, size, crc, reserved = struct.unpack_from('<IIII', raw, 8)
        current, backup, first, last = struct.unpack_from('<QQQQ', raw, 24)
        entries_lba, count, entry_size, array_crc = struct.unpack_from('<QIII', raw, 72)
        result.update(current_lba=current, alternate_lba=backup, first_usable=first,
                      last_usable=last, disk_guid=str(uuid.UUID(bytes_le=raw[56:72])),
                      entries_lba=entries_lba, entry_count=count, entry_size=entry_size)
        if revision != 0x10000 or not 92 <= size <= block or reserved:
            raise ValueError('invalid header revision, size or reserved field')
        copy = bytearray(raw[:size]); copy[16:20] = bytes(4)
        if binascii.crc32(copy) & 0xffffffff != crc:
            result['errors'].append('header CRC mismatch')
        blocks = total // block
        if current != lba or backup != (blocks-1 if lba == 1 else 1) or first > last or last >= blocks-1:
            result['errors'].append('invalid current/alternate/usable LBA geometry')
        if not count or entry_size < 128 or entry_size % 128 or count * entry_size > MAX_ARRAY_BYTES:
            raise ValueError('invalid or excessive GPT entry array size')
        array_bytes = count * entry_size
        array_blocks = (array_bytes + block-1) // block
        if entries_lba < 2 or entries_lba + array_blocks > blocks-1:
            raise ValueError('partition entry array is out of bounds')
        if not (entries_lba + array_blocks <= first or entries_lba > last):
            result['errors'].append('entry array overlaps usable range (gdisk j/k geometry)')
        if lba == 1 and entries_lba + array_blocks > first:
            result['errors'].append('primary array does not end before first usable LBA')
        if lba == blocks-1 and entries_lba <= last:
            result['errors'].append('backup array does not start after last usable LBA')
        array = read(entries_lba * block, array_bytes)
        result['array_crc32'] = f'{array_crc:08x}'
        if binascii.crc32(array) & 0xffffffff != array_crc:
            result['errors'].append('entry array CRC mismatch')
        parts = []
        for index in range(count):
            entry = array[index*entry_size:(index+1)*entry_size]
            if entry[:16] == bytes(16):
                continue
            start, end, attrs = struct.unpack_from('<QQQ', entry, 32)
            part = {'index': index+1, 'name': entry[56:128].decode('utf-16le', errors='replace').split('\0')[0],
                    'type_guid': str(uuid.UUID(bytes_le=entry[:16])),
                    'unique_guid': str(uuid.UUID(bytes_le=entry[16:32])),
                    'first_lba': start, 'last_lba': end, 'attributes': f'0x{attrs:016x}'}
            if end < start or start < first or end > last:
                result['errors'].append(f'partition {index+1} outside usable range')
            for other in parts:
                if start <= other['last_lba'] and other['first_lba'] <= end:
                    result['errors'].append(f'partition overlap {other["index"]}/{index+1}')
            parts.append(part)
        result['partitions'] = parts
        result['valid'] = not result['errors']
    except (ValueError, struct.error) as error:
        result['errors'].append(str(error))
    return result

def audit(read, total, block):
    if block not in (512, 4096) or total < 6*block or total % block:
        raise ValueError('unsupported block size or unaligned/too small LUN capacity')
    primary = header(read, total, block, 1)
    backup = header(read, total, block, total//block-1)
    result = {'read_only': True, 'total_bytes': total, 'block_bytes': block,
              'primary': primary, 'backup': backup}
    if primary['valid'] and backup['valid']:
        same = all(primary[k] == backup[k] for k in ('disk_guid', 'first_usable', 'last_usable', 'entry_count', 'entry_size', 'array_crc32', 'partitions'))
        result['assessment'] = 'GPT copies agree; no repair indicated' if same else 'both copies validate but disagree; resolve from backups before writing'
        result['consistent'] = same
    elif backup['valid']:
        result['consistent'] = False
        result['assessment'] = 'only backup validates; compare with baseline before restoring primary'
    elif primary['valid']:
        result['consistent'] = False
        result['assessment'] = 'only primary validates; compare with baseline before rebuilding backup'
    else:
        result['consistent'] = False
        result['assessment'] = 'neither copy validates; use independent GPT/PIT/partition backup evidence'
    return result

def regular(path):
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError('use regular image/capture files, not a live disk device')
    return path

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path)
    p.add_argument('--head', type=Path)
    p.add_argument('--tail', type=Path)
    p.add_argument('--total-bytes', type=int)
    p.add_argument('--block-bytes', type=int, default=4096)
    args = p.parse_args()
    if args.image:
        if args.head or args.tail or args.total_bytes:
            p.error('--image is exclusive with capture options')
        with regular(args.image).open('rb') as stream:
            def read(offset, size):
                stream.seek(offset); data = stream.read(size)
                if len(data) != size: raise ValueError('truncated read')
                return data
            result = audit(read, args.image.stat().st_size, args.block_bytes)
    else:
        if not (args.head and args.tail and args.total_bytes):
            p.error('supply --image or --head --tail --total-bytes')
        head = regular(args.head).read_bytes(); tail = regular(args.tail).read_bytes()
        if len(head) + len(tail) > args.total_bytes:
            p.error('head and tail captures overlap')
        capture = Capture(args.total_bytes, [(0, head), (args.total_bytes-len(tail), tail)])
        result = audit(capture.read, capture.total, args.block_bytes)
    print(json.dumps(result, indent=2))
    return 0 if result['consistent'] else 2

if __name__ == '__main__':
    raise SystemExit(main())
