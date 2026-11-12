"""Read mapped virtual addresses in an unchanged split dyld cache."""
from pathlib import Path
import struct


class Cache:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.mappings = []
        for path in sorted(self.directory.glob('dyld_shared_cache_arm64*')):
            if path.stat().st_size < 512:
                continue
            with path.open('rb') as stream:
                header = stream.read(512)
                if header[:16].rstrip(b'\0') != b'dyld_v1   arm64':
                    continue
                offset, count = struct.unpack_from('<II', header, 16)
                stream.seek(offset)
                for _ in range(count):
                    va, size, fileoff, maximum, initial = struct.unpack('<3Q2I', stream.read(32))
                    self.mappings.append((va, va+size, fileoff, path))
        self.main = (self.directory/'dyld_shared_cache_arm64').read_bytes()
        offset, count = struct.unpack_from('<II', self.main, 0x1c0)
        self.images = {}
        for i in range(count):
            va, _, _, name, _ = struct.unpack_from('<3Q2I', self.main, offset+i*32)
            end = self.main.index(b'\0', name)
            self.images[self.main[name:end].decode()] = va

    def locate(self, va, size=1):
        for low, high, offset, path in self.mappings:
            if low <= va and va+size <= high:
                return path, offset+va-low
        raise ValueError(f'Unmapped address {va:x}+{size:x}')

    def read(self, va, size):
        path, offset = self.locate(va, size)
        with path.open('rb') as stream:
            stream.seek(offset)
            result = stream.read(size)
        if len(result) != size:
            raise ValueError('Short mapped read')
        return result

    def u64(self, va):
        return struct.unpack('<Q', self.read(va, 8))[0]

    def u32(self, va):
        return struct.unpack('<I', self.read(va, 4))[0]

    def string(self, va, maximum=512):
        try:
            data = self.read(va, maximum)
            return data.split(b'\0', 1)[0].decode('utf-8', errors='replace')
        except ValueError:
            return ''

    def sections(self, image):
        header = self.read(image, 32)
        magic, _, _, _, count, size, _, _ = struct.unpack('<8I', header)
        assert magic == 0xfeedfacf
        commands = self.read(image+32, size)
        at = 0
        result = []
        for _ in range(count):
            command, length = struct.unpack_from('<II', commands, at)
            if command == 0x19:
                name, va, vm_size, fileoff, filesize, _, _, nsects, _ = struct.unpack_from('<16s4Q4I', commands, at+8)
                for i in range(nsects):
                    sect, seg, address, size = struct.unpack_from('<16s16sQQ', commands, at+72+i*80)
                    result.append((seg.rstrip(b'\0').decode(), sect.rstrip(b'\0').decode(), address, size))
            at += length
        return result
