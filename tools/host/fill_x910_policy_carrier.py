"""Write the owner key and the signed OS/SystemOS VerifiedRoot manifests into the CI kernel's zero policy carrier.

The CI links libX910VerifiedRoot.a with an empty carrier (magic "X910VRPL", count 0) so that no Apple-derived data and
no owner key ever enter the public runner. Here the carrier is located by its magic, checked to be exactly as built
(all zero, capacities as declared), and filled in place: the 395-byte trusted anchor, both manifests, their byte
counts in the policy records and finally the count. Policy pointers (relocated by the linker) are never touched.
Every manifest is re-verified with openssl against the owner public key before it is written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ROOT/'artifacts/ipados-root'


def require(value, message):
    if not value:
        raise SystemExit(message)


def manifest(folder, expected_blocks, expected_uuid):
    data = (folder/'manifest.bin').read_bytes()
    meta = json.loads((folder/'manifest.json').read_text())
    header, signature = data[:160], data[160:544]
    require(header[:8] == b'VROOT01\0' and meta['block_count'] == expected_blocks and
            meta['volume_uuid'] == expected_uuid and len(data) == 544 + 32 * expected_blocks, f'Unexpected manifest {folder}')
    (folder/'check-header.bin').write_bytes(header)
    (folder/'check-signature.bin').write_bytes(signature)
    subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(POLICIES/'owner-keys/owner-public.pem'), '-signature',
                    str(folder/'check-signature.bin'), str(folder/'check-header.bin')], check=True, capture_output=True)
    return data, meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path, help='Kernel Mach-O to fill in place (a copy made for this candidate)')
    args = parser.parse_args()
    kernel = bytearray(args.kernel.read_bytes())
    at = kernel.find(b'X910VRPL')
    require(at >= 0 and kernel.find(b'X910VRPL', at + 1) < 0, 'Policy carrier magic missing or ambiguous')
    version, os_cap, sys_cap = struct.unpack_from('<QQQ', kernel, at + 8)
    require(version == 1, 'Unknown carrier layout')
    count_at, policies_at, key_at = at + 32, at + 40, at + 72
    # Manifest regions are page aligned after the key, in file order; locate them from the carrier start.
    os_at = at + (72 + 395 + 4095) // 4096 * 4096
    sys_at = os_at + (os_cap + 4095) // 4096 * 4096
    require(struct.unpack_from('<Q', kernel, count_at)[0] == 0, 'Carrier already filled')
    require(struct.unpack_from('<Q', kernel, policies_at + 8)[0] == 0 and struct.unpack_from('<Q', kernel, policies_at + 24)[0] == 0,
            'Carrier policy sizes are not empty')
    require(not any(kernel[key_at:key_at + 395]) and not any(kernel[os_at:sys_at + sys_cap]), 'Carrier region is not zero')
    os_data, os_meta = manifest(POLICIES/'policy-os', 1483785, '04769D26-2CA0-4825-B443-E2E5F88300F2')
    sys_data, sys_meta = manifest(POLICIES/'policy-systemos', 806400, '8846FE78-2910-4297-AF97-D59BB6F8FC16')
    anchor = (POLICIES/'policy-os/trusted-key.bin').read_bytes()
    require(len(anchor) == 395 and anchor == (POLICIES/'policy-systemos/trusted-key.bin').read_bytes(), 'Both policies need the same owner anchor')
    require(len(os_data) <= os_cap and len(sys_data) <= sys_cap, 'Manifest exceeds carrier capacity')
    kernel[key_at:key_at + 395] = anchor
    kernel[os_at:os_at + len(os_data)] = os_data
    kernel[sys_at:sys_at + len(sys_data)] = sys_data
    struct.pack_into('<Q', kernel, policies_at + 8, len(os_data))
    struct.pack_into('<Q', kernel, policies_at + 24, len(sys_data))
    struct.pack_into('<Q', kernel, count_at, 2)
    args.kernel.write_bytes(kernel)
    record = dict(kernel_sha256=hashlib.sha256(kernel).hexdigest(), carrier_file_offset=at, policy_count=2,
                  trusted_key_sha256=hashlib.sha256(anchor).hexdigest(),
                  os=dict(manifest_sha256=hashlib.sha256(os_data).hexdigest(), image_sha256=os_meta['image_sha256'],
                          volume_uuid=os_meta['volume_uuid']),
                  systemos=dict(manifest_sha256=hashlib.sha256(sys_data).hexdigest(), image_sha256=sys_meta['image_sha256'],
                                volume_uuid=sys_meta['volume_uuid']))
    args.kernel.with_suffix('.policy.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
