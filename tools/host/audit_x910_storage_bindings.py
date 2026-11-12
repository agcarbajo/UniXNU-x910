"""Derive NativeUfs's original IOBlockStorageDevice bindings from the pinned kernelcache, as UniXNU's
audit-storage-interface.py + build-native-virtio-bindings.py do, but driven by the CI-built NativeUfs.o.

The original IOStorageFamily is prelinked from the unchanged kernelcache f18b4df8... with slide -0x1000000, so its
addresses do not depend on the source kernel. The original vtable is the unique 16-zero-byte-prefixed table in its
__DATA_CONST whose every slot that NativeUfsBlock inherits from the source kernel points at that kernel export.
Each storage import of NativeUfs.o then binds to the original pointer of its own slot; the constructor, base
destructor and metaclass are found by the same instruction patterns as the upstream audit.
Output: the CI input ci/x910-storage-bindings.json (addresses only; no Apple bytes).
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'sources/UniXNU/kits/NativePrelink'))
import native_prelink as np


def require(value, message):
    if not value:
        raise SystemExit(message)


def page_target(address, adrp, second):
    immediate = ((adrp >> 5 & 0x7ffff) << 2) | (adrp >> 29 & 3)
    if immediate & 0x100000:
        immediate -= 0x200000
    return (address & ~4095) + immediate * 4096, second >> 10 & 4095


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, default=ROOT/'artifacts/xnu-apfs-aes-sandbox')
    parser.add_argument('--imports', type=Path, required=True, help='x910-native-ufs-imports.json from the CI artifact')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    imports = json.loads(args.imports.read_text())
    kernel = (args.candidate/'kernel.macho').read_bytes()
    plan = json.loads((args.candidate/'kernel.json').read_text())
    require(plan['original_sha256'] == 'f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7', 'Unexpected kernelcache')
    native = np.macho(kernel)
    exports = np.exports(kernel, native)
    by_name = {name: va for va, names in exports.items() for name in names}
    extents = [e for e in plan['extents'] if e['module'] == 'com.apple.iokit.IOStorageFamily']
    const = next(e for e in extents if e['segment'] == '__DATA_CONST')
    text = next(e for e in extents if e['segment'] == '__TEXT_EXEC')

    def read(va, length):
        at = np.backed_offset(native['segments'], va, length, len(kernel))
        return kernel[at:at + length]

    require(hashlib.sha256(read(text['va'], text['size'])).hexdigest() ==
            plan['original_executable_sha256']['com.apple.iokit.IOStorageFamily'], 'Original storage code changed')
    slots = imports['vtable_slots']
    require(len(slots) == 190, 'NativeUfsBlock vtable shape changed')
    own = ('__ZN14NativeUfsBlock', '__ZNK14NativeUfsBlock')
    inherited = {i: name for i, name in enumerate(slots) if not name.startswith(own) and name in by_name}
    blob = read(const['va'], const['size'])
    found = []
    for at in range(0, len(blob) - 192 * 8 + 1, 8):
        if blob[at:at + 16] != bytes(16):
            continue
        pointers = struct.unpack_from('<190Q', blob, at + 16)
        if all(pointers[i] == by_name[name] for i, name in inherited.items()):
            found.append((const['va'] + at, pointers))
    require(len(found) == 1, f'Original IOBlockStorageDevice dispatch not unique ({len(found)} tables)')
    table, pointers = found[0]
    bindings = {}
    for i, name in enumerate(slots):
        if name in imports['storage_imports']:
            require(text['va'] <= pointers[i] < text['va'] + text['size'], f'Slot {i} outside original storage text')
            bindings[name] = pointers[i]
    # Protected constructor: stp/mov/bl IOService ctor/adrp+add vtable+16/str/ldp/ret, storing exactly table+16.
    constructors = []
    for address in range(text['va'], text['va'] + text['size'] - 32, 4):
        words = struct.unpack('<8I', read(address, 32))
        if (words[:2] != (0xa9bf7bfd, 0x910003fd) or words[2] & 0xfc000000 != 0x94000000 or
                words[3] & 0x9f00001f != 0x90000008 or words[4] & 0xffc003ff != 0x91000108 or
                words[5:] != (0xf9000008, 0xa8c17bfd, 0xd65f03c0)):
            continue
        page, low = page_target(address + 12, words[3], words[4])
        if page + low == table + 16:
            constructors.append(address)
    require(len(constructors) == 1, 'Original protected constructor not unique')
    destructor = pointers[0] - 4
    require(struct.unpack('<I', read(destructor, 4))[0] & 0xfc000000 == 0x14000000, 'Unexpected base destructor shape')
    require(all(read(pointers[i], 4) == struct.pack('<I', 0xd4200020) for i in (0, 1)), 'Abstract destructors are not traps')
    a, add, ret = struct.unpack('<3I', read(pointers[7], 12))
    require(a & 0x9f00001f == 0x90000000 and add & 0xffc003ff == 0x91000000 and ret == 0xd65f03c0, 'Unexpected metaclass getter')
    page, low = page_target(pointers[7], a, add)
    special = {'__ZN20IOBlockStorageDeviceC2EPK11OSMetaClass': constructors[0],
               '__ZN20IOBlockStorageDeviceD2Ev': destructor,
               '__ZN20IOBlockStorageDevice10gMetaClassE': page + low,
               '__ZTV20IOBlockStorageDevice': table}
    for name in imports['storage_imports']:
        if name in special:
            bindings[name] = special[name]
        require(name in bindings, 'Unqualified original storage import ' + name)
        require(not name.endswith(('D0Ev', 'D1Ev')), 'Concrete driver must not import abstract complete destruction')
    record = dict(object_sha256=imports['object_sha256'], kernelcache_sha256=plan['original_sha256'],
                  candidate_sha256=hashlib.sha256(kernel).hexdigest(), original_vtable=hex(table),
                  inherited_kernel_slots_matched=len(inherited),
                  bindings={n: hex(v) for n, v in sorted(bindings.items())}, original_code_modified=False)
    args.out.write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
