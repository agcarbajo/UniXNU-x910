"""Inspect an IPA's executable metadata and graphics imports without extracting or modifying it."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import zipfile


def version(value):
    return f'{value >> 16}.{(value >> 8) & 255}.{value & 255}'


def cstring(data, start, stop):
    return data[start:stop].split(b'\0', 1)[0].decode('utf-8', errors='replace')


def macho(data):
    magic = struct.unpack_from('>I', data)[0]
    slices = []
    if magic in (0xcafebabe, 0xcafebabf):
        count = struct.unpack_from('>I', data, 4)[0]
        if count > 32:
            raise ValueError('Unreasonable universal binary slice count')
        stride = 32 if magic == 0xcafebabf else 20
        for i in range(count):
            at = 8+i*stride
            cpu, subtype = struct.unpack_from('>II', data, at)
            offset, size = struct.unpack_from('>QQ' if stride == 32 else '>II', data, at+8)
            if offset+size > len(data):
                raise ValueError('Slice outside executable')
            slices.append((cpu, subtype, data[offset:offset+size]))
    elif magic in (0xcffaedfe, 0xcefaedfe):
        cpu, subtype = struct.unpack_from('<II', data, 4)
        slices = [(cpu, subtype, data)]
    else:
        raise ValueError(f'Unsupported executable magic {magic:x}')
    output = []
    for cpu, subtype, blob in slices:
        is64 = struct.unpack_from('<I', blob)[0] == 0xfeedfacf
        ncmds, sizeofcmds = struct.unpack_from('<II', blob, 16)
        at = 32 if is64 else 28
        end = at+sizeofcmds
        if end > len(blob):
            raise ValueError('Load commands outside executable')
        item = dict(cpu=hex(cpu), subtype=hex(subtype), bytes=len(blob), loads=[], encryption=[], versions=[])
        symtab = None
        for _ in range(ncmds):
            cmd, size = struct.unpack_from('<II', blob, at)
            kind = cmd & 0x7fffffff
            if size < 8 or at+size > end:
                raise ValueError('Invalid load command extent')
            if kind == 2:
                symtab = struct.unpack_from('<4I', blob, at+8)
            if kind in (0xc, 0x18, 0x1f, 0x23):
                name = struct.unpack_from('<I', blob, at+8)[0]
                item['loads'].append(dict(name=cstring(blob, at+name, at+size), command=hex(cmd), weak=kind == 0x18))
            if kind in (0x21, 0x2c):
                item['encryption'].append(dict(zip(('cryptoff', 'cryptsize', 'cryptid'), struct.unpack_from('<III', blob, at+8))))
            if kind == 0x32:
                platform, minimum, sdk = struct.unpack_from('<III', blob, at+8)
                item['versions'].append(dict(command='LC_BUILD_VERSION', platform=platform, minimum=version(minimum), sdk=version(sdk)))
            elif kind in (0x24, 0x25, 0x2f):
                minimum, sdk = struct.unpack_from('<II', blob, at+8)
                item['versions'].append(dict(command=hex(cmd), minimum=version(minimum), sdk=version(sdk)))
            at += size
        undefined = []
        if symtab:
            offset, count, strings, string_size = symtab
            stride = 16 if is64 else 12
            if offset+count*stride > len(blob) or strings+string_size > len(blob):
                raise ValueError('Symbol table outside executable')
            for i in range(count):
                index, kind = struct.unpack_from('<IB', blob, offset+i*stride)
                if kind & 0xe == 0 and index:
                    undefined.append(cstring(blob, strings+index, strings+string_size))
        item['undefined_graphics_symbols'] = sorted(s for s in undefined if s.startswith(('_gl', '_OBJC_CLASS_$_EAGL', '_OBJC_CLASS_$_CAEAGL', '_kEAGL')))
        item['undefined_symbols_count'] = len(undefined)
        output.append(item)
    return output


def inspect(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        infos = [n for n in names if n.startswith('Payload/') and n.count('/') == 2 and n.endswith('/Info.plist')]
        if len(infos) != 1:
            raise ValueError('Expected one top-level app bundle')
        info = plistlib.loads(archive.read(infos[0]))
        prefix = infos[0].rsplit('/', 1)[0]+'/'
        executable = prefix+info['CFBundleExecutable']
        payload = archive.read(executable)
        keys = ('CFBundleIdentifier', 'CFBundleExecutable', 'CFBundleShortVersionString', 'CFBundleVersion',
                'MinimumOSVersion', 'UIDeviceFamily', 'UIRequiredDeviceCapabilities', 'UISupportedInterfaceOrientations',
                'DTPlatformVersion', 'DTSDKName', 'DTXcode')
        result = dict(ipa=str(path.resolve()), ipa_bytes=path.stat().st_size, ipa_sha256=digest.hexdigest(),
                      executable=executable, executable_bytes=len(payload), executable_sha256=hashlib.sha256(payload).hexdigest(),
                      info={key: info[key] for key in keys if key in info}, slices=macho(payload))
        embedded = [n for n in names if n.startswith(prefix) and n.endswith('.dylib')]
        result['embedded_libraries'] = [dict(path=n, slices=macho(archive.read(n))) for n in embedded]
        result['file_extensions'] = dict(Counter(n.rsplit('.', 1)[-1].lower() for n in names if not n.endswith('/')))
        result['compressed_texture_assets'] = [n for n in names if n.lower().endswith(('.pvr', '.ccz', '.ktx', '.astc'))]
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ipa', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = inspect(args.ipa)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(f"Inspected {report['info']['CFBundleIdentifier']}: {len(report['slices'])} architecture slice(s); IPA unchanged")
