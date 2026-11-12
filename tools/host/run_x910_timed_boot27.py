"""Boot an installed iPadOS 27 test kernel once, relying on the loader's unattended return (misc + Gunyah watchdog).

Usage: run_x910_timed_boot27.py <kernel.macho> <kernel.macho.adt> <menu.toml> <label>
Does not write device blocks. Refuses unless the ESP holds exactly these files, the default entry is ipados27-test and its
arguments carry x910-loader-misc=1 and x910-loader-wdt=<60..600>, the tablet is the SM-X910 in TWRP and the battery is >=15 %.
Saves artifacts/.tmp/<label>-return.json with the observed disconnect and recovery age.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    kernel, adt, menu, label = sys.argv[1:5]
    if not re.fullmatch(r'[a-z0-9-]+', label):
        raise SystemExit('label: lowercase letters, digits, hyphens')
    output = ROOT/'artifacts/.tmp'/(label + '-return.json')
    if output.exists():
        raise SystemExit('label already used')
    k, a, m = sha(kernel), sha(adt), sha(menu)
    text = Path(menu).read_text()
    if not re.search(r'^default\s*=\s*"ipados27-test"$', text, re.M):
        raise SystemExit('menu default is not ipados27-test')
    entry = next(t for t in text.split('[[entry]]') if 'id = "ipados27-test"' in t)
    args = re.search(r'^args = "(.*)"$', entry, re.M)[1].split()
    wdt = [int(x.split('=')[1]) for x in args if x.startswith('x910-loader-wdt=')]
    if 'x910-loader-misc=1' not in args or len(wdt) != 1 or not 60 <= wdt[0] <= 600:
        raise SystemExit('27 entry lacks the loader return arguments')
    # The kernel pings the Gunyah watchdog for x910-wdt-ping seconds; the bite (and the return) comes about a minute after that.
    ping = [int(x.split('=')[1]) for x in args if x.startswith('x910-wdt-ping=')]
    wait_seconds = max(420, (ping[0] if ping else 0) + 300)
    state = remote.shell('getprop ro.twrp.version; cat /proc/cmdline; cat /sys/class/power_supply/battery/capacity')
    assert 'androidboot.em.model=SM-X910' in state
    # Owner 2026-11-08: the battery is no limit while it is above 5 %.
    assert int([l.strip() for l in state.splitlines() if l.strip()][-1]) > 5, 'Charge the tablet first'
    observed = remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
mkdir -p /tmp/x910-boot27
mount -t vfat -o ro /dev/block/sda36 /tmp/x910-boot27
trap 'umount /tmp/x910-boot27' EXIT
sha256sum /tmp/x910-boot27/EFI/UniXNU/X910/kernel-ipados27.macho /tmp/x910-boot27/EFI/UniXNU/X910/kernel-ipados27.macho.adt /tmp/x910-boot27/EFI/UniXNU/unixnu.toml
''')
    got = [l.split()[0] for l in observed.splitlines() if l.strip()]
    if got != [k, a, m]:
        raise SystemExit('ESP does not hold the expected 27 kernel/ADT/menu: ' + str(got))
    start = time.monotonic()
    started = datetime.now(timezone.utc).isoformat()
    subprocess.run(remote.adb_command('reboot'), check=True, timeout=15)
    disconnected = False
    for _ in range(12):
        r = subprocess.run(remote.adb_command('get-state'), capture_output=True, text=True, timeout=5)
        if r.returncode or r.stdout.strip() != 'recovery':
            disconnected = True
            break
        time.sleep(2)
    assert disconnected, 'Reboot did not disconnect recovery'
    print('Verified 27 kernel/ADT/menu; reboot and disconnect observed', flush=True)
    subprocess.run(remote.adb_command('wait-for-recovery'), check=True, timeout=wait_seconds)
    recovery = remote.shell('cat /proc/uptime; cat /sys/class/power_supply/battery/capacity')
    assert float(recovery.split()[0]) < 120, 'Recovery uptime is stale'
    result = dict(label=label, started_utc=started, elapsed_seconds=round(time.monotonic() - start, 1), recovery=recovery,
                  kernel_sha256=k, adt_sha256=a, menu_sha256=m, loader_wdt=wdt[0])
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
