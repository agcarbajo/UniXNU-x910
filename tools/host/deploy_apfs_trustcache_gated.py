"""Install the sheng-security APFS + trust cache gated candidate on the X910 ESP.

Stages the prelinked kernel, its ADT and the real static trust cache sidecar,
reusing the restore volume already on the ESP. The 6-second reset is gated in
the kernel on the static trust cache being loaded with crypto/PRNG ready. The
previous mount checkpoint stays as a control entry. Boot and GPT are untouched.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import x910_remote_adb as remote
from inspect_xnu_candidate import inspect

ROOT = Path(__file__).resolve().parents[1]
MOUNT = '/tmp/x910-apfs-trustcache-esp'
BOOT_V26 = '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22'
GPT_IDENTITY = 'cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a'
PRIOR_CONFIG = ROOT / 'config/x910-apfs-mount-checkpoint.toml'
RESTORE_SHA = 'aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    candidate = ROOT / 'artifacts/xnu-apfs-trustcache-gated'
    manifest = json.loads((candidate / 'manifest.json').read_text())
    kernel = candidate / 'kernel.macho'
    adt = candidate / 'kernel.macho.adt'
    trustcache = candidate / 'kernel.macho.trustcache'
    config = ROOT / 'config/x910-apfs-trustcache.toml'

    # Candidate integrity and QEMU gate qualification.
    if sha(kernel.read_bytes()) != manifest['kernel_sha256'] or sha(adt.read_bytes()) != manifest['adt_sha256']:
        raise RuntimeError('Candidate/ADT changed after preparation')
    if sha(trustcache.read_bytes()) != manifest['trustcache_sidecar_sha256']:
        raise RuntimeError('Trust cache sidecar changed')
    if not (manifest.get('reset_probe_installed') and manifest.get('trust_cache_runtime') and
            manifest.get('native_cs_hash_cache') and manifest.get('dt_panic_region') and
            manifest.get('prelink') and manifest.get('crypto_provider') == 'original Apple corecrypto' and
            manifest.get('original_apple_executable_unchanged') and manifest.get('restore_volume') and
            not manifest.get('main_ipados_system') and not manifest.get('apple_userland_executed')):
        raise RuntimeError('Manifest does not describe the reviewed gated candidate')
    qualified = json.loads((candidate / 'qemu/result.json').read_text())
    if not (qualified.get('passed') and qualified.get('gate_smc_reached') and
            qualified.get('trust_cache_static_loaded') and not qualified.get('fell_through') and
            not qualified.get('panicked_before_gate') and qualified['kernel_sha256'] == manifest['kernel_sha256']):
        raise RuntimeError('Require the exact passing QEMU gate qualification')
    inspect(kernel.read_bytes())

    # Device preconditions.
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
        if old != PRIOR_CONFIG.read_bytes():
            raise RuntimeError('The expected previous APFS mount menu changed')
        loader = ROOT / 'artifacts/darwinboot-owned/DarwinBootOwned.efi'
        if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/DarwinBootOwned.efi').split()[0] != sha(loader.read_bytes()):
            raise RuntimeError('Owned-DRAM loader changed')
        # Reuse the restore volume already present and verified on the ESP.
        if remote.shell(f'sha256sum {MOUNT}/EFI/UniXNU/X910/restore-apfs.img').split()[0] != RESTORE_SHA:
            raise RuntimeError('Restore volume on the ESP changed')
        # Keep the prior mount checkpoint kernel as a control entry.
        if not remote.shell(f'test -e {MOUNT}/EFI/UniXNU/X910/kernel-apfs-mount.macho && echo ok\n').strip().endswith('ok'):
            raise RuntimeError('Control mount kernel missing')
        available, unit = map(int, remote.shell(f'stat -f -c "%a %S" {MOUNT}').split())
        if available * unit < kernel.stat().st_size + adt.stat().st_size + trustcache.stat().st_size + config.stat().st_size + 4194304:
            raise RuntimeError('Insufficient ESP space for the new candidate')
        remote.shell(f'set -eu\n' + '\n'.join(
            f'test ! -e {MOUNT}/EFI/UniXNU/X910/{n}' for n in
            ('kernel-apfs-trustcache.macho', 'kernel-apfs-trustcache.macho.adt', 'kernel-apfs-trustcache.macho.trustcache')) + '\n')
    finally:
        remote.shell(f'umount {MOUNT}\n')

    files = [kernel, adt, trustcache, config]
    targets = ['EFI/UniXNU/X910/kernel-apfs-trustcache.macho',
               'EFI/UniXNU/X910/kernel-apfs-trustcache.macho.adt',
               'EFI/UniXNU/X910/kernel-apfs-trustcache.macho.trustcache',
               'EFI/UniXNU/unixnu.toml']
    staged = []
    for index, file in enumerate(files):
        target = '/tmp/x910-apfs-trustcache-' + str(index)
        staged.append((target, remote.stage_gzip(file, target, folder)))
    lines = ['set -eu', f'mount -t vfat /dev/block/by-name/unixnuesp {MOUNT}', f"trap 'umount {MOUNT}' EXIT"]
    for (source, digest), destination in zip(staged, targets):
        lines += [f'cp {source} {MOUNT}/{destination}',
                  f'test "$(sha256sum {MOUNT}/{destination} | cut -d \' \' -f 1)" = {digest}']
    lines.append('sync')
    remote.shell('\n'.join(lines) + '\n')

    record = dict(status='deployed; not rebooted', host=remote.HOST, serial=remote.SERIAL,
                  hashes=dict(zip(targets, [x[1] for x in staged])),
                  restore_volume_reused=True, boot_written=False, gpt_written=False,
                  ci_run=manifest.get('ci_run'), kernel_sha256=manifest['kernel_sha256'],
                  trust_cache_runtime=True, native_cs_hash_cache=True, dt_panic_region=True,
                  trustcache_module=manifest.get('trustcache_module'),
                  reset_gate=manifest.get('reset_gate'), qemu_gate_qualified=True,
                  apple_userland_executed=False, main_ipados_system=False,
                  note='Reset after 6s proves trust cache loaded + APFS mounted + reached launchd launch on hardware; EL0/launchd execution not proven (AMFI ApplePMGRNub pending)')
    (folder / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({'record': str(folder / 'record.json'), **record}, indent=2))


if __name__ == '__main__':
    main()
