"""ADT and trust cache for booting from the ipadosroot UFS partition instead of the md0 restore ramdisk.

Same reviewed owned-memory tree as prepare_apfs_trustcache_candidate.py (crypto-hash-method, TrustCache placeholder,
amfi-only-platform-code), but without the RAMDisk placeholder: DarwinBoot refuses a RAMDisk node when no initrd is
given. The trust cache bundle carries both original IPSW modules, the OS StaticTrustCache and the Cryptex1
SystemTrustCache, as sheng's payload does.
"""
import argparse
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from prepare_ramdisk_root_adt import decode, add_memory_map_placeholder, set_chosen_property
from make_x910_bootstrap_adt import node


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--memory', type=lambda v: int(v, 0), default=0x20000000)
    parser.add_argument('--root-uuid', help='select the root IOMedia by UUID (/chosen/root-matching)')
    parser.add_argument('--packed-data', action='store_true', help='PackedRAMDisk placeholder for the DBRDISK1 Data seed')
    # The following follow sheng's make-sheng-adt.py (same SoC, same iPad7,1 target), established on hardware there and by
    # ios-sweet: they describe the target identity the unchanged OS reads from the tree, not Apple silicon or fuses.
    parser.add_argument('--ipad-identity', action='store_true',
                        help='Root model iPad7,1/J120 (hw.product, MobileGestalt device class), /product artwork as an iPad '
                             'Pro 12.9-inch, /buttons without a Home button (home-button-type 2) and the /chosen security '
                             'tuple 0,0,1,1 that takes mobileactivationd to its native Hactivation branch')
    parser.add_argument('--unique-chip-id', type=lambda v: int(v, 16), default=None,
                        help='/chosen unique-chip-id (8 bytes) seeding IOPlatformUUID; a software identity, not a silicon ID')
    parser.add_argument('--chip-id', type=lambda v: int(v, 16), default=None)
    parser.add_argument('--cpu-regs', default=None,
                        help='Comma-separated MPIDR affinity values for /cpus (first = boot CPU); more than one adds /psci')
    parser.add_argument('--psci-method', choices=['smc', 'hvc'], default='smc')
    parser.add_argument('--gpu-addon', action='store_true',
                        help='GpuAddon placeholder: DarwinBoot then requires <kernel>.gpuaddon (make-gpu-addon.py NGPUADD2) beside the kernel')
    parser.add_argument('--text-fixup', action='append', default=[],
                        help="/chosen/text-fixups entry, as sheng's make-sheng-adt.py: <file name>,<file offset>,<original>,<replacement>")
    args = parser.parse_args()
    if (args.unique_chip_id is None) != (args.chip_id is None):
        parser.error('--unique-chip-id and --chip-id go together')
    tree = decode((ROOT/'artifacts/xnu-owned-dram/kernel.macho.adt').read_bytes())
    chosen = next(c for c in tree[1] if dict(c[0]).get('name') == b'chosen\0')
    if args.text_fixup:
        chosen[0].append(('text-fixups', b''.join(f.encode() + b'\0' for f in args.text_fixup)))
    existing = [v for k, v in chosen[0] if k == 'crypto-hash-method']
    if existing and existing != [b'sha2-384\0']:
        raise SystemExit('Wrong crypto hash method')
    if not existing:
        chosen[0].append(('crypto-hash-method', b'sha2-384\0'))
    # Owned RAM window requested from DarwinBoot (its parser accepts 256 MiB..8 GiB, 2 MiB aligned; allocation still
    # needs one real conventional-memory run). 512 MiB held the restore ramdisk boot; the main OS needs more.
    sizes = [i for i, (k, v) in enumerate(chosen[0]) if k == 'darwinboot-memory-size']
    if len(sizes) != 1:
        raise SystemExit('Expected exactly one darwinboot-memory-size')
    chosen[0][sizes[0]] = ('darwinboot-memory-size', struct.pack('<Q', args.memory))
    if args.root_uuid:
        # sheng's /chosen/root-matching: the root is the IOMedia whose UUID is the main OS volume.
        chosen[0].append(('root-matching', ('<dict><key>IOProviderClass</key><string>IOMedia</string>'
                                            '<key>IOPropertyMatch</key><dict><key>UUID</key><string>' +
                                            args.root_uuid.upper() + '</string></dict></dict>\0').encode()))

    def child(name):
        return next(c for c in tree[1] if dict(c[0]).get('name') == name.encode() + b'\0')

    def set_prop(item, key, value):
        props = item[0]
        for i, (k, _) in enumerate(props):
            if k == key:
                props[i] = (key, value); return
        props.append((key, value))

    if args.ipad_identity:
        # hw.product/hw.machine/hw.target come from the root model/target-type; MobileGestalt prefix-matches hw.product
        # against iPhone/iPod/iPad (the bootstrap model made it report an iPod).
        set_prop(tree, 'model', b'iPad7,1\0')
        set_prop(tree, 'target-type', b'J120\0')
        for key, value in (('certificate-production-status', 0), ('effective-production-status-ap', 0),
                           ('certificate-security-mode', 1), ('effective-security-mode-sep', 1)):
            set_prop(chosen, key, struct.pack('<I', value))
        product = child('product')
        for key, value in (('product-name', b'iPad Pro (12.9-inch) (2nd generation)\0'),
                           ('product-description', b'iPad Pro (12.9-inch) (2nd generation)\0'),
                           ('artwork-device-idiom', b'pad\0'), ('artwork-device-subtype', struct.pack('<I', 2732)),
                           ('artwork-scale-factor', struct.pack('<I', 2)), ('artwork-display-gamut', b'P3\0'),
                           ('compatible-device-fallback', b'iPad6,7\0'), ('thin-bezel', struct.pack('<I', 1))):
            set_prop(product, key, value)
        # No 'menu' entry: no Home button; 2 is the non-mechanical answer BSPlatform passes through (as sheng).
        tree[1].insert(tree[1].index(product), ([('name', b'buttons\0'), ('compatible', b'buttons\0'),
                                                 ('device_type', b'buttons\0'), ('button-names', b'hold\0voldown\0volup\0'),
                                                 ('home-button-type', struct.pack('<I', 2))], []))
    if args.unique_chip_id is not None:
        set_prop(chosen, 'unique-chip-id', struct.pack('<Q', args.unique_chip_id))
        set_prop(chosen, 'chip-id', struct.pack('<I', args.chip_id))
    if args.ipad_identity:
        # This kernel's CONFIG_VNODES clips desiredvnodes to 1024; XNU reads /defaults first (sheng: vnode jetsam killed
        # idle daemons about once a second). memory/64K + 1024 for the iPad7,1's 4 GiB, as sheng uses.
        set_prop(child('defaults'), 'kern.maxvnodes', struct.pack('<I', 66560))
    if args.cpu_regs:
        regs = [int(v, 0) for v in args.cpu_regs.split(',')]
        cpus = child('cpus')
        template = dict(cpus[1][0][0])
        # SM8550: cpu0-2 Cortex-A510, cpu3-6 Cortex-A715, cpu7 Cortex-X3 (sm8550.dtsi).
        kinds = ['arm,cortex-a510'] * 3 + ['arm,cortex-a715'] * 4 + ['arm,cortex-x3']
        cpus[1][:] = [([('name', ('cpu%d' % i).encode() + b'\0'), ('state', b'running\0' if i == 0 else b'waiting\0'),
                        ('reg', struct.pack('<I', reg)), ('device_type', b'cpu\0'),
                        ('compatible', (kinds[i] if i < len(kinds) else 'arm,armv8') .encode() + b'\0'),
                        ('timebase-frequency', template['timebase-frequency'])], [])
                      for i, reg in enumerate(regs)]
        if len(regs) > 1:
            tree[1].insert(tree[1].index(cpus) + 1, ([('name', b'psci\0'), ('compatible', b'arm,psci-1.0\0'),
                                                      ('method', args.psci_method.encode() + b'\0')], []))

    def encode(item):
        props, children = item
        return node(dict(props)['name'][:-1].decode(), [(k, v) for k, v in props if k != 'name'], [encode(c) for c in children])

    adt = add_memory_map_placeholder(encode(tree), 'TrustCache')
    # DarwinBoot (X910 UFS-DMA variant) fills this with a 256 KiB block below 4 GiB for NativeUfs's lists.
    adt = add_memory_map_placeholder(adt, 'X910UfsDma')
    adt = set_chosen_property(adt, 'amfi-only-platform-code', struct.pack('<I', 1))
    if args.packed_data:
        # DBRDISK1 Data seed: DarwinBoot keeps it packed, NativeRamBlock serves it sparse (persistent, no ephemeral-storage).
        adt = add_memory_map_placeholder(adt, 'PackedRAMDisk')
    if args.gpu_addon:
        # The owner GPU userland files, written into Data by the kernel with sheng-gpu-addon=1 (zzy-native-gpu-addon-mount.patch).
        adt = add_memory_map_placeholder(adt, 'GpuAddon')
    if adt.count(b'GpuAddon\0') != (1 if args.gpu_addon else 0):
        raise SystemExit('Unexpected GpuAddon placeholders in the UFS root ADT')
    if adt.count(b'RAMDisk\0') != (1 if args.packed_data else 0) or (b'PackedRAMDisk\0' in adt) != args.packed_data:
        raise SystemExit('Unexpected RAMDisk placeholders in the UFS root ADT')
    (args.candidate/'kernel.macho.adt').write_bytes(adt)
    subprocess.run([sys.executable, ROOT/'tools/build_trustcache_sidecar.py', '--modules', 'static', 'system',
                    '--output', args.candidate/'kernel.macho.trustcache'], check=True)


if __name__ == '__main__':
    main()
