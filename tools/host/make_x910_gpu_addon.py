"""Pack the CI-built owner Metal userland (ci/x910-metal-userland.py output) into a GPU addon with UniXNU's own
scripts/make-gpu-addon.py, unchanged, and build the matching owner trust bundle.

  python tools/make_x910_gpu_addon.py <metal-userland artifact dir> <original kernel.macho.trustcache> <out dir> [make-gpu-addon options]

The upstream script reads build/adreno-metal-plugin below its own tree, so it runs from a scratch tree that holds a copy of it and
of the artifact. Before packing, the three CDHashes of trust.json are checked against the signatures actually in the files.
Output: <out>/x910.gpuaddon (NGPUADD2) and <out>/owner-trust.bundle(+.json).
"""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import make_x910_owner_trust  # noqa: E402

CS_MAGIC_EMBEDDED, CS_MAGIC_CODEDIRECTORY = 0xfade0cc0, 0xfade0c02


def cdhash(binary):
    """SHA-256 CDHash (first 20 bytes) of the primary CodeDirectory of a thin Mach-O, as codesign reports it."""
    import struct
    data = binary.read_bytes()
    if struct.unpack_from('<I', data)[0] != 0xfeedfacf:
        raise SystemExit('Not a thin 64-bit Mach-O: ' + str(binary))
    ncmds = struct.unpack_from('<I', data, 16)[0]
    at = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, at)
        if cmd == 0x1d:  # LC_CODE_SIGNATURE
            offset, length = struct.unpack_from('<II', data, at + 8)
            blob = data[offset:offset + length]
            magic, _, count = struct.unpack_from('>III', blob)
            if magic != CS_MAGIC_EMBEDDED:
                raise SystemExit('Unexpected signature superblob')
            for i in range(count):
                slot, where = struct.unpack_from('>II', blob, 12 + 8 * i)
                if slot == 0:
                    cd_magic, cd_length = struct.unpack_from('>II', blob, where)
                    if cd_magic != CS_MAGIC_CODEDIRECTORY or blob[where + 37] != 2:  # hashType SHA-256
                        raise SystemExit('Primary CodeDirectory is not SHA-256')
                    return hashlib.sha256(blob[where:where + cd_length]).hexdigest()[:40]
        at += size
    raise SystemExit('Unsigned: ' + str(binary))


def main():
    artifact, original, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    trust = json.loads((artifact/'trust.json').read_text())
    actual = {'cdhash': cdhash(artifact/'NativeAdrenoMetal.bundle/NativeAdrenoMetal'),
              'daemon_cdhash': cdhash(artifact/'adrenoprobed'),
              'turnip_cdhash': cdhash(artifact/'NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib')}
    if any(actual[k] != trust[k] for k in actual):
        raise SystemExit('trust.json differs from the signatures in the files: %s' % actual)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch)
        (tree/'scripts').mkdir()
        shutil.copyfile(ROOT/'sources/UniXNU/scripts/make-gpu-addon.py', tree/'scripts/make-gpu-addon.py')
        shutil.copytree(artifact, tree/'build/adreno-metal-plugin')
        target = out/'x910.gpuaddon'
        if target.exists():
            target.unlink()
        subprocess.run([sys.executable, '-I', tree/'scripts/make-gpu-addon.py', *sys.argv[4:], target], check=True)
    subprocess.run([sys.executable, ROOT/'tools/make_x910_owner_trust.py', original, artifact/'trust.json', out/'owner-trust.bundle'],
                   check=True)
    print('addon', hashlib.sha256((out/'x910.gpuaddon').read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
