"""Write the X910's own Adreno zap shader (Samsung vendor a740_zap.mbn, signed for this tablet's TrustZone) into the CI kernel's
empty zap carrier (ci/build-x910-adreno-ci.py: magic "X910ZAPCARRIER01", 64-bit size 0, 8 pad bytes, 16 KiB of zeros).

The image never enters the public runner. The carrier must be found exactly once and be all zero; the image must be the pinned
vendor file and pass the same ELF checks GpuPowerProbe makes before its first SMC. The kernel is changed in place (use a copy).
  python tools/fill_x910_zap_carrier.py <kernel.macho> [<a740_zap.mbn>]
"""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
# Local copy (never published) of the X910 vendor partition's firmware/a740_zap.mbn, as extracted for the Ubuntu port.
DEFAULT = ROOT/'artifacts/gpu-inputs/a740_zap.mbn'
ZAP_SHA256 = '803d0f79977428ceee70516a78a3940870eab64525e2eaad3f4aece27ca39a6a'
MAGIC, CAPACITY = b'X910ZAPCARRIER01', 16384


def check_zap(image):
    # GpuPowerProbe's zapAndSecure checks, in order: ELF32, >= 2 program headers, first not PT_LOAD, a hash segment, the
    # loadable span inside gpu_micro_code_mem (0x2000 bytes), the ELF header + hash inside the 16 KiB metadata buffer.
    if len(image) < 52 or image[:5] != b'\x7fELF\x01':
        raise SystemExit('Not an ELF32 image')
    phoff = struct.unpack_from('<I', image, 28)[0]
    phent, phnum = struct.unpack_from('<HH', image, 42)
    if phent != 32 or not 2 <= phnum <= 16 or phoff + phnum * 32 > len(image):
        raise SystemExit('Unexpected program headers')
    ph = [struct.unpack_from('<8I', image, phoff + 32 * i) for i in range(phnum)]
    if ph[0][0] == 1:
        raise SystemExit('First program header is loadable')
    hashes = [i for i in range(1, phnum) if (ph[i][6] >> 24) & 7 == 2]
    if not hashes:
        raise SystemExit('No hash segment')
    loads = [p for p in ph if p[0] == 1 and (p[6] >> 24) & 7 != 2 and p[5]]
    lo = min(p[3] for p in loads)
    hi = max((p[3] + p[5] + 0xfff) & ~0xfff for p in loads)
    if hi - lo > 0x2000:
        raise SystemExit('Loadable span exceeds gpu_micro_code_mem')
    hash_header = ph[hashes[0]]
    if ph[0][4] > len(image) or hash_header[1] + hash_header[4] > len(image) or ph[0][4] + hash_header[4] > 0x4000:
        raise SystemExit('Metadata exceeds the probe buffer')
    return dict(program_headers=phnum, load_span=hi - lo)


def main():
    kernel = Path(sys.argv[1])
    image = Path(sys.argv[2] if len(sys.argv) > 2 else DEFAULT).read_bytes()
    if hashlib.sha256(image).hexdigest() != ZAP_SHA256:
        raise SystemExit('Zap image differs from the pinned X910 vendor a740_zap.mbn')
    if len(image) > CAPACITY:
        raise SystemExit('Zap image exceeds the carrier')
    layout = check_zap(image)
    data = bytearray(kernel.read_bytes())
    at = data.find(MAGIC)
    if at < 0 or data.count(MAGIC) != 1:
        raise SystemExit('Kernel has no single zap carrier')
    if data[at + 16:at + 32 + CAPACITY] != bytes(16 + CAPACITY):
        raise SystemExit('Zap carrier is not empty as built')
    before = hashlib.sha256(data).hexdigest()
    struct.pack_into('<Q', data, at + 16, len(image))
    data[at + 32:at + 32 + len(image)] = image
    kernel.write_bytes(data)
    report = dict(kernel_before_sha256=before, kernel_sha256=hashlib.sha256(data).hexdigest(), carrier_file_offset=at,
                  zap_sha256=ZAP_SHA256, zap_bytes=len(image), **layout)
    kernel.with_name(kernel.name + '.zap.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
