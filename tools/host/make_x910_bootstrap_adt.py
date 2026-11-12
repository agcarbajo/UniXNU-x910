#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
# CHRP layout and ADT baseline adapted from UniXNU contributors (2026),
# UniXNU-sheng/scripts/make-sheng-adt.py, d92e7996b9d407a83b8db486b7f633c651d8683c.
# The upstream license is retained in device-x910/LICENSE.Unixnu.
"""Build a single-core X910 ADT from validated EFI evidence, without storage/GPU.

The observed allocation is NOT hardcoded into the ADT. DarwinBoot allocates
its own contiguous window at boot and supplies PhysicalBase/MemorySize.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import zlib

from x910_preflight_report import validate

ROOT = Path(__file__).resolve().parents[1]
DTB_SHA256 = '613b3bb7729d55d1c60aaeda348a098163b79aed1efbf24cdcc582ff0d58ccc4'


def node(name, properties=(), children=()):
    properties = [('name', name.encode('ascii')+b'\0'), *properties]
    if len({key for key, _ in properties}) != len(properties):
        raise ValueError('Duplicate ADT property')
    output = struct.pack('<II', len(properties), len(children))
    for key, value in properties:
        if len(key.encode('ascii')) >= 32:
            raise ValueError('ADT property name too long')
        output += struct.pack('<32sI', key.encode('ascii'), len(value))
        output += value + bytes(-len(value) % 4)
    return output+b''.join(children)


def nvram_proxy():
    # Volatile CHRP bank consumed by IODTNVRAM, not Samsung persistent NVRAM.
    def header(name, byte_count):
        result = bytearray(struct.pack('<BBH12s', 0x70, 0, byte_count//16, name))
        checksum = sum(result)
        while checksum > 255:
            checksum = (checksum & 255)+(checksum >> 8)
        result[1] = checksum
        return result
    bank = bytearray(8192)
    bank[:16] = header(b'nvram', 32)
    bank[32:48] = header(b'common', 2064)
    bank[2096:2112] = header(b'free', len(bank)-2096)
    struct.pack_into('<I', bank, 16, zlib.adler32(bank[20:]))
    return [('nvram-bank-size', struct.pack('<I', len(bank))),
            ('nvram-bank-count', struct.pack('<I', 1)),
            ('nvram-current-bank', struct.pack('<I', 0)),
            ('nvram-proxy-data', bytes(bank))]


def generate(raw_report, dtb):
    observed = validate(raw_report.decode('ascii'))
    if hashlib.sha256(dtb).hexdigest() != DTB_SHA256:
        raise ValueError('The reviewed Samsung DTB is required')
    if observed['cpu_implementer'] != '0x41' or observed['cpu_part'] != '0xd46' or observed['boot_cpu_affinity'] != '0x0':
        raise ValueError('Boot CPU differs from reviewed X910 DTB CPU0 (Cortex-A510)')
    if observed['cntfrq_hz'] != 19200000:
        raise ValueError('Unexpected X910 architectural counter frequency')
    p32 = lambda value: struct.pack('<I', value)
    p64 = lambda value: struct.pack('<Q', value)
    tree = node('device-tree', [
        ('model', b'SM-X910-bootstrap\0'),
        ('compatible', b'samsung,gts9uwifi\0qcom,sm8550\0'),
        ('#address-cells', p32(2)), ('#size-cells', p32(2)),
    ], [
        node('chosen', [
            ('random-seed', os.urandom(64)),
            ('darwinboot-memory-size', p64(observed['tested_window']['bytes'])),
            # No dram-base/dram-size: separated banks cannot be described as
            # linear RAM. The actual owned window comes from loader boot_args.
            ('osenvironment', b'main\0'),
            ('crypto-hash-method', b'sha2-384\0'),
            *nvram_proxy(),
        ], [node('memory-map'), node('manifest-properties')]),
        node('cpus', children=[node('cpu0', [
            ('state', b'running\0'), ('reg', p32(0)),
            ('device_type', b'cpu\0'), ('compatible', b'arm,cortex-a510\0'),
            ('timebase-frequency', p32(observed['cntfrq_hz'])),
        ])]),
        node('defaults', [('sleep-disabled', p32(1))]),
        node('options'),
        node('product', [('product-name', b'Samsung Galaxy Tab S9 Ultra\0'),
                         ('model', b'SM-X910\0')]),
        node('arm-io', [('device_type', b'arm-io\0'),
                        ('#address-cells', p32(2)), ('#size-cells', p32(2)),
                        ('ranges', struct.pack('<QQQ', 0, 0x17000000, 0x380000))], [
            node('intc', [('compatible', b'arm,gic-v3\0'),
                          ('reg', struct.pack('<QQQQ', 0x100000, 0x10000, 0x180000, 0x200000)),
                          ('redistributor-stride', p64(0x40000))]),
        ]),
    ])
    provenance = {
        'purpose': 'X910 single-core kernel entry candidate; not an iPadOS root or hardware-complete port',
        'report_sha256': hashlib.sha256(raw_report).hexdigest(),
        'samsung_dtb_sha256': DTB_SHA256,
        'adt_sha256': hashlib.sha256(tree).hexdigest(), 'adt_bytes': len(tree),
        'cntfrq_hz': observed['cntfrq_hz'], 'owned_memory_request': observed['tested_window']['bytes'],
        'fixed_physical_window': False, 'cpu_count': 1,
        'storage_nodes': False, 'gpu_nodes': False, 'xnu_hardware_tested': False,
        'framebuffer_source': 'DarwinBoot GOP -> boot_args.Video; not an invented ADT display driver',
    }
    return tree, provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--dtb', type=Path, default=ROOT/'artifacts/kernel-preflight/x910-hardware/gts9u-pinned.dtb')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    tree, provenance = generate(args.report.read_bytes(), args.dtb.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(tree)
    args.output.with_suffix(args.output.suffix+'.json').write_text(json.dumps(provenance, indent=2)+'\n')
    print(json.dumps(provenance, indent=2))


if __name__ == '__main__':
    main()
