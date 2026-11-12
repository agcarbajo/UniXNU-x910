"""Replace the installed kernel-ufs-root candidate on the ESP with a newer one (same menu and ADT; the original trust cache, or an owner bundle around it).

Optionally replaces the packed Data seed with its matching compiled UUID.
Refuses unless the ESP still holds exactly the previously deployed kernel/ADT/trust cache (and the old seed if selected), and checks the new files
by hash in tablet RAM and after copying. Boot, GPT, Android and Ubuntu are not written.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import struct

import x910_remote_adb as remote
from make_x910_owner_trust import ORIGINAL_SHA256, check_owner_bundle

ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-ufs-root-esp'
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'
TARGET = 'EFI/UniXNU/X910/kernel-ufs-root.macho'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--previous', type=Path, required=True, help='record.json of the deployment being replaced')
    parser.add_argument('--data-seed', type=Path, help='replace the packed Data seed together with the kernel')
    parser.add_argument('--data-seed-report', type=Path, help='CI JSON containing the new seed hash, size and UUID')
    parser.add_argument('--previous-data-seed-sha256', help='expected installed seed hash, required when replacing it')
    parser.add_argument('--owner-trust', type=Path, help='owner trust bundle (tools/make_x910_owner_trust.py) installed instead of '
                        'the original bundle; accepted only if it carries the original candidate modules byte for byte')
    parser.add_argument('--gpu-addon', type=Path, help='GPU addon (NGPUADD2) installed as <kernel>.gpuaddon; the candidate ADT must '
                        'carry the GpuAddon placeholder (prepare_ufs_root_adt.py --gpu-addon), and without this option it must not')
    args = parser.parse_args()
    if any((args.data_seed, args.data_seed_report, args.previous_data_seed_sha256)) and not all(
            (args.data_seed, args.data_seed_report, args.previous_data_seed_sha256)):
        parser.error('seed replacement requires --data-seed, --data-seed-report and --previous-data-seed-sha256')
    previous = json.loads(args.previous.read_text())
    policy = json.loads((args.candidate/'kernel.policy.json').read_text())
    files = {TARGET: args.candidate/'kernel.macho', TARGET+'.adt': args.candidate/'kernel.macho.adt',
             TARGET+'.trustcache': args.candidate/'kernel.macho.trustcache'}
    new = {t: sha(p.read_bytes()) for t, p in files.items()}
    if new[TARGET] != policy['kernel_sha256'] or policy['policy_count'] != 2:
        raise SystemExit('Candidate is not a filled two-policy kernel')
    if new[TARGET+'.trustcache'] != ORIGINAL_SHA256:
        raise SystemExit('Trust cache is not the original static+system bundle')
    owner_cdhashes = None
    if args.owner_trust:
        owner_cdhashes = check_owner_bundle(args.owner_trust.read_bytes(), files[TARGET+'.trustcache'].read_bytes())
        files[TARGET+'.trustcache'] = args.owner_trust
        new[TARGET+'.trustcache'] = sha(args.owner_trust.read_bytes())
    old = {TARGET: previous['kernel_sha256'], TARGET+'.adt': previous['adt_sha256'], TARGET+'.trustcache': previous['trustcache_sha256']}
    # DarwinBoot refuses a GpuAddon placeholder without the file and the file without the placeholder: both change together.
    addon_target = TARGET + '.gpuaddon'
    placeholder = b'GpuAddon\0' in files[TARGET+'.adt'].read_bytes()
    old[addon_target] = previous.get('gpu_addon_sha256') or 'absent'
    if args.gpu_addon:
        blob = args.gpu_addon.read_bytes()
        if not placeholder or blob[:8] != b'NGPUADD2' or len(blob) < 24 or struct.unpack_from('<Q', blob, 16)[0] != len(blob):
            raise SystemExit('GPU addon needs an NGPUADD2 file and a candidate ADT with the GpuAddon placeholder')
        files[addon_target] = args.gpu_addon
        new[addon_target] = sha(blob)
    elif placeholder:
        raise SystemExit('Candidate ADT has a GpuAddon placeholder but no --gpu-addon was given')
    else:
        new[addon_target] = 'absent'
    seed_report = None
    if args.data_seed:
        seed_report = json.loads(args.data_seed_report.read_text())
        seed = args.data_seed.read_bytes()
        if len(seed) < 32:
            raise SystemExit('Truncated packed Data seed')
        magic, version, page, logical, count = struct.unpack_from('<8sIIQQ', seed)
        if (magic, version, page) != (b'DBRDISK1', 1, 4096) or not 0 < logical <= 16*1024**3 or logical % 4096:
            raise SystemExit('Seed exceeds the reviewed 16 GiB driver or has an invalid header')
        if (sha(seed) != seed_report['final_sha256'] or len(seed) != seed_report['final_bytes']
                or logical != seed_report['logical_bytes']):
            raise SystemExit('Seed does not match its CI report')
        if seed_report['volume_uuid'].upper().encode() not in (args.candidate/'kernel.macho').read_bytes():
            raise SystemExit('New Data volume UUID is not present in the candidate kernel')
        before = args.previous_data_seed_sha256
        if len(before) != 64 or any(c not in '0123456789abcdef' for c in before):
            raise SystemExit('Invalid previous seed hash')
        if previous.get('data_seed_sha256', before) != before:
            raise SystemExit('Previous seed hash differs from the deployment record')
        seed_target = 'EFI/UniXNU/X910/x910-data.dbr'
        files[seed_target] = args.data_seed
        new[seed_target] = sha(seed)
        old[seed_target] = before
    elif previous.get('data_seed_sha256'):
        # A kernel-only update must still preserve the seed recorded with it.
        old['EFI/UniXNU/X910/x910-data.dbr'] = previous['data_seed_sha256']
    remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(dd if=/dev/block/sda bs=4096 skip=2 count=2 2>/dev/null | sha256sum | cut -d' ' -f1)" = {GPT_ARRAY}
mkdir -p {MOUNT}
''')
    folder = args.candidate/datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    lines = ['set -eu', f'mount -t vfat /dev/block/sda36 {MOUNT}', f"trap 'umount {MOUNT}' EXIT"]
    for target, digest in old.items():
        if digest == 'absent':
            lines.append(f'test ! -e {MOUNT}/{target}')
        else:
            lines.append(f'test "$(sha256sum {MOUNT}/{target} | cut -d\' \' -f1)" = {digest}')
    if new[addon_target] == 'absent' and old[addon_target] != 'absent':
        lines += [f'rm -f {MOUNT}/{addon_target}', f'test ! -e {MOUNT}/{addon_target}']
    for index, (target, source) in enumerate(files.items()):
        if new[target] == old[target]:
            continue
        ram = f'/tmp/x910-ufs-update-{index}'
        subprocess.run(['adb', '-s', remote.SERIAL, 'push', str(source), ram], check=True, capture_output=True, timeout=900)
        lines += [f'test "$(sha256sum {ram} | cut -d\' \' -f1)" = {new[target]}', f'cp {ram} {MOUNT}/{target}',
                  f'test "$(sha256sum {MOUNT}/{target} | cut -d\' \' -f1)" = {new[target]}', f'rm -f {ram}']
    lines.append('sync')
    remote.shell('\n'.join(lines) + '\n', timeout=600)
    record = dict(previous, status='deployed; not rebooted', kernel_sha256=new[TARGET], adt_sha256=new[TARGET+'.adt'],
                  trustcache_sha256=new[TARGET+'.trustcache'], replaced=str(args.previous), retired={})
    for observed in ('data_mount_hardware_confirmed', 'hardware_photo', 'hardware_report'):
        record.pop(observed, None)  # Observations belong to the preceding kernel, never a new candidate.
    if new[addon_target] == 'absent':
        record.pop('gpu_addon_sha256', None)
    else:
        record['gpu_addon_sha256'] = new[addon_target]
    if owner_cdhashes:
        record.update(owner_trust_cdhashes=owner_cdhashes, original_trustcache_sha256=ORIGINAL_SHA256)
    else:
        record.pop('owner_trust_cdhashes', None)
        record.pop('original_trustcache_sha256', None)
    if seed_report:
        record.update(data_seed_sha256=seed_report['final_sha256'], data_volume_uuid=seed_report['volume_uuid'],
                      data_logical_bytes=seed_report['logical_bytes'], replaced_data_seed_sha256=args.previous_data_seed_sha256)
    (folder/'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
