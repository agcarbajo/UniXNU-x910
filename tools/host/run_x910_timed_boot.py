"""Boot an already verified X910 candidate through its timed recovery entry.

Does not deploy files or write device blocks. Refuses another kernel/menu or an
entry without the 300-second return. Saves the observed reboot and recovery age.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version')
    parser.add_argument('--label', help='Unique suffix for a repeat of the same verified candidate')
    args = parser.parse_args()
    if not re.fullmatch(r'v[0-9]+', args.version):
        parser.error('Expected a candidate version such as v37')
    if args.label and not re.fullmatch(r'[a-z0-9-]+', args.label):
        parser.error('Run label must contain only lowercase letters, digits and hyphens')
    candidate = ROOT / 'artifacts' / ('xnu-ufs-root-gpu-' + args.version)
    record_path = sorted(candidate.glob('deploy-*/record.json'))[-1]
    record = json.loads(record_path.read_text())
    kernel = hashlib.sha256((candidate / 'kernel.macho').read_bytes()).hexdigest()
    assert record['kernel_sha256'] == kernel
    expected_menu = record['esp_config_readback_sha256']
    state = remote.shell('getprop ro.twrp.version; cat /proc/cmdline; cat /sys/class/power_supply/battery/capacity')
    assert 'androidboot.em.model=SM-X910' in state
    assert int([line.strip() for line in state.splitlines() if line.strip()][-1]) >= 15, 'Charge the tablet before another round'
    observed = remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
mkdir -p /tmp/x910-boot-verify
mount -t vfat -o ro /dev/block/sda36 /tmp/x910-boot-verify
trap 'umount /tmp/x910-boot-verify' EXIT
sha256sum /tmp/x910-boot-verify/EFI/UniXNU/X910/kernel-ufs-root.macho
sha256sum /tmp/x910-boot-verify/EFI/UniXNU/unixnu.toml
cat /tmp/x910-boot-verify/EFI/UniXNU/unixnu.toml
''')
    lines = [line.strip() for line in observed.splitlines() if line.strip()]
    assert lines[0].split()[0] == kernel and lines[1].split()[0] == expected_menu
    menu = '\n'.join(lines[2:])
    assert re.search(r'^default\s*=\s*"ipados-metal"$', menu, re.M)
    entry = next(t for t in menu.split('[[entry]]') if 'id = "ipados-metal"' in t)
    boot_args = re.search(r'^args = "(.*)"$', entry, re.M)[1]
    assert 'x910-return-twrp=300' in boot_args.split() and len(boot_args) <= 1017
    run_name = args.version + ('-'+args.label if args.label else '')
    output = ROOT / 'artifacts/.tmp' / (run_name + '-return.json')
    if output.exists():
        raise SystemExit('This version already has a return record; preserve it and use the next version')
    start = time.monotonic()
    started = datetime.now(timezone.utc).isoformat()
    subprocess.run(remote.adb_command('reboot'), check=True, timeout=15)
    disconnected = False
    for _ in range(12):
        result = subprocess.run(remote.adb_command('get-state'), capture_output=True, text=True, timeout=5)
        if result.returncode or result.stdout.strip() != 'recovery':
            disconnected = True
            break
        time.sleep(2)
    assert disconnected, 'Reboot did not disconnect recovery'
    print('Verified kernel/menu; reboot and disconnect observed', flush=True)
    subprocess.run(remote.adb_command('wait-for-recovery'), check=True, timeout=520)
    recovery = remote.shell('cat /proc/uptime; cat /sys/class/power_supply/battery/capacity; cat /sys/class/power_supply/battery/status')
    assert float(recovery.split()[0]) < 120, 'Recovery uptime is stale'
    result = dict(version=args.version, started_utc=started,
                  elapsed_seconds=round(time.monotonic()-start, 1),
                  recovery=recovery, disconnected=disconnected,
                  kernel_sha256=kernel, menu_sha256=expected_menu)
    output.write_text(json.dumps(result, indent=2)+'\n')
    record.update(autonomous_return=result, status='booted; automatic recovery return confirmed; report pending')
    record_path.write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
