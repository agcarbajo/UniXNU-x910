"""Replace the exactly preserved PAN continuation with a qualified visible checkpoint.

No new partition or boot write; keeps all other menu controls.
"""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path

import x910_remote_adb as remote
from inspect_xnu_candidate import inspect

ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-apfs-tc-panic-esp'
BOOT_V26 = '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22'
GPT_IDENTITY = 'cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a'
PRIOR_CONFIGS = [ROOT / 'config/x910-ignition-complete.toml']
RESTORE_SHA = 'aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, default=ROOT / 'artifacts/xnu-apfs-aes-restore-tc')
    candidate = parser.parse_args().candidate
    manifest = json.loads((candidate / 'manifest.json').read_text())
    kernel = candidate / 'kernel.macho'
    adt = candidate / 'kernel.macho.adt'
    trustcache = candidate / 'kernel.macho.trustcache'
    config = ROOT / 'config/x910-restore-trustcache.toml'

    if sha(kernel.read_bytes()) != manifest['kernel_sha256'] or sha(adt.read_bytes()) != manifest['adt_sha256']:
        raise RuntimeError('Candidate/ADT changed after preparation')
    if sha(trustcache.read_bytes()) != manifest['trustcache_sidecar_sha256']:
        raise RuntimeError('Trust cache sidecar changed')
    if not (manifest.get('trust_cache_runtime') and manifest.get('native_cs_hash_cache') and
            manifest.get('dt_panic_region') and manifest.get('prelink') and
            manifest.get('original_apple_executable_unchanged') and manifest.get('restore_volume')):
        raise RuntimeError('Manifest does not describe the reviewed panic-screen candidate')
    q = json.loads((candidate / 'restore-qualification.json').read_text())
    newloader = ROOT/'artifacts/darwinboot-owned-tcv1/DarwinBootOwned.efi'
    if not (q.get('qualified') and q['kernel_sha256']==manifest['kernel_sha256'] and q['loader_sha256']==sha(newloader.read_bytes()) and q['trustcache_sha256']==manifest['trustcache_sidecar_sha256']):
        raise RuntimeError('Require exact restore-cache continuation qualification')
    audit=json.loads((candidate/'pmgr-abi-audit.json').read_text())
    if not (audit.get('passed') and audit['kernel_sha256']==manifest['kernel_sha256'] and manifest.get('sheng_pmgr') and manifest.get('native_pan') and manifest.get('native_aes') and manifest.get('required_loader') and not manifest.get('reset_probe_installed')):
        raise RuntimeError('Final PMGR ABI audit missing')
    aes=json.loads((candidate/'aes-abi-audit.json').read_text())
    if not (aes.get('passed') and aes['kernel_sha256']==manifest['kernel_sha256'] and aes['slots']==181):
        raise RuntimeError('Final AES dispatch audit missing')
    inspect(kernel.read_bytes())

    boot = remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test "$(blockdev --getsize64 /dev/block/by-name/unixnuesp)" = 536870912
test "$(cat /sys/class/block/sda/sda36/start)" = 1729298432
test "$(stat -f -c %T /tmp)" = tmpfs
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
sha256sum /dev/block/by-name/boot
''').split()[0]
    if boot != BOOT_V26:
        raise RuntimeError('Expected validated v26 boot')
    if sha(remote.exec_out('dd', 'if=/dev/block/sda', 'bs=4096', 'skip=2', 'count=2')) != GPT_IDENTITY:
        raise RuntimeError('GPT identity changed')

    folder = candidate / datetime.now(timezone.utc).strftime('deploy-%Y%m%dT%H%M%SZ')
    folder.mkdir()
    remote.shell(f'set -eu\nmkdir -p {MOUNT}\nmount -t vfat -o ro /dev/block/by-name/unixnuesp {MOUNT}\n')
    try:
        old = remote.exec_out('cat', MOUNT + '/EFI/UniXNU/unixnu.toml')
        (folder / 'unixnu.before.toml').write_bytes(old)
        if old not in [p.read_bytes() for p in PRIOR_CONFIGS]:
            raise RuntimeError('The expected previous trust cache menu changed')
        loader = ROOT / 'artifacts/darwinboot-owned/DarwinBootOwned.efi'
        if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/DarwinBootOwned.efi').split()[0] != sha(loader.read_bytes()):
            raise RuntimeError('Owned-DRAM loader changed')
        if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/restore-apfs.img').split()[0] != RESTORE_SHA:
            raise RuntimeError('Restore volume on the ESP changed')
        present = {}
        for name in ('X910/kernel-pmgr-pan.macho', 'X910/kernel-pmgr-pan.macho.adt',
                     'X910/kernel-pmgr-pan.macho.trustcache', 'unixnu.toml'):
            out = remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/{name} 2>/dev/null || true').split()
            present['EFI/UniXNU/' + name] = out[0] if out else None
        available, unit = map(int, remote.shell(f'stat -f -c "%a %S" {MOUNT}').split())
        # The currently installed PAN kernel has an exact preserved local copy.
        # Replace only this reviewed file in place while TWRP owns the ESP.
        preserved = ROOT/'artifacts/xnu-ignition-complete-v2/kernel.macho'
        preserved_sha = sha(preserved.read_bytes())
        if preserved_sha != '5b3d92c36f0d1bfe8725c03a7bb95149e25f4614ea2aca0dde9493bd9d9463a4' or present.get('EFI/UniXNU/X910/kernel-pmgr-pan.macho') != preserved_sha:
            raise RuntimeError('Installed PAN kernel is not the exact locally preserved file')
        reclaim = preserved.stat().st_size
        if available * unit + reclaim < kernel.stat().st_size + adt.stat().st_size + trustcache.stat().st_size + config.stat().st_size + 4194304:
            raise RuntimeError('Insufficient ESP space for the new candidate')
    finally:
        remote.shell(f'umount {MOUNT}\n')

    files = [kernel, adt, trustcache, newloader, config]
    targets = ['EFI/UniXNU/X910/kernel-pmgr-pan.macho',
               'EFI/UniXNU/X910/kernel-pmgr-pan.macho.adt',
               'EFI/UniXNU/X910/kernel-pmgr-pan.macho.trustcache',
               'EFI/UniXNU/X910/DarwinBootRestore.efi',
               'EFI/UniXNU/unixnu.toml']
    staged = []
    for index, (file, destination) in enumerate(zip(files, targets)):
        digest = sha(file.read_bytes())
        if present.get(destination) == digest:
            staged.append((None, digest))   # already identical on the ESP; not re-sent
            continue
        target = '/tmp/x910-apfs-tc-panic-' + str(index)
        staged.append((target, remote.stage_gzip(file, target, folder)))
    lines = ['set -eu', f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}', f"trap 'umount {MOUNT}' EXIT"]
    # Config last: it is the final entry of targets.
    for (source, digest), destination in zip(staged, targets):
        if source is not None:
            lines.append(f'cp {source} {MOUNT}/{destination}')
        lines.append(f'test "$(sha256sum {MOUNT}/{destination} | cut -d \' \' -f 1)" = {digest}')
    lines.append('sync')
    remote.shell('\n'.join(lines) + '\n')

    record = dict(status='deployed; not rebooted', host=remote.HOST, serial=remote.SERIAL,
                  hashes=dict(zip(targets, [x[1] for x in staged])),
                  restore_volume_reused=True, boot_written=False, gpt_written=False,
                  kernel_sha256=manifest['kernel_sha256'], panic_screen=True,
                  expected_panic=q.get('expected_panic'), expected_screen='Actual continuation or original initproc panic', expected_reset=None,
                  preserved_previous_kernel=str(preserved), preserved_previous_kernel_sha256=preserved_sha, note='Original restore v1 trust cache, normal native AES continuation, no artificial checkpoint; not an iPadOS desktop.')
    (folder / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({'record': str(folder / 'record.json'), **record}, indent=2))


if __name__ == '__main__':
    main()
