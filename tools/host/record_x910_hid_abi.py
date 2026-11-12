"""Check a local prelink of the X910 candidate against UniXNU's own IOHIDDevice qualification and record the ABI the public CI needs.

  python3 tools/record_x910_hid_abi.py <candidate kernel.macho> [ci/x910-hid-abi.json]

The CI runner never sees Apple binaries, so scripts/build-native-hid-input.py cannot run there. Its checks (lines up to the generated
header) run here unchanged over the candidate: original instruction hash, the 207-slot vtable, the overrides, constructor and
handleReport boundaries. With an output path the slot table is written; without one, the candidate must match the recorded file.
"""
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'sources/UniXNU/scripts/build-native-hid-input.py'


def qualify(candidate):
    text = SCRIPT.read_text()
    start = text.index("V9_SHA=")
    middle = text.index("p=ROOT/'build/native-prelink/")
    after = text.index("b=p.read_bytes()")
    end = text.index("header='''")
    sys.path.insert(0, str(ROOT / 'sources/UniXNU/kits/NativePrelink'))
    scope = {'hashlib': hashlib, 'json': json, 'struct': struct, 'p': candidate}
    exec("from native_prelink import macho,backed_offset,exports\n"
         "def require(value,why):\n    if not value:raise SystemExit(why)\n", scope)
    exec(text[start:middle] + text[after:end], scope)
    return scope['methods'], scope['vptr'], scope['plan']['original_executable_sha256']['com.apple.iokit.IOHIDFamily']


def main():
    methods, vptr, digest = qualify(Path(sys.argv[1]))
    abi = {'source': 'UniXNU scripts/build-native-hid-input.py checks over a local X910 prelink',
           'original_text_sha256': digest, 'vtable': hex(vptr), 'methods': [hex(m) for m in methods]}
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(abi, indent=1) + '\n')
    else:
        recorded = json.loads((ROOT / 'ci-worktree/ci/x910-hid-abi.json').read_text())
        # Inherited slots point into this kernel; only the slots CI binds are fixed.
        first = recorded['methods']
        if recorded['original_text_sha256'] != digest or recorded['vtable'] != hex(vptr):
            raise SystemExit('The candidate differs from the recorded HID ABI')
        # Slot 180 is the kernel's __cxa_pure_virtual, which NativeHidInput overrides and CI never binds.
        slots = (0, 1, 7, 12, 14, 21, 23, 76, 81, 82, 86, 87, 91, 92, 93, 101, 132, 140, *range(168, 180), *range(181, 207))
        differ = [i for i in slots if first[i] != hex(methods[i])]
        if differ:
            raise SystemExit('Slots differ from the recorded HID ABI: %s' % differ)
    print('PASS: original IOHIDDevice qualified,', digest)


if __name__ == '__main__':
    main()
