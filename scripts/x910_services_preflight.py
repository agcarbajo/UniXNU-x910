#!/usr/bin/env python3
"""Read-only X910 Apple-services baseline. No flashing or device writes.

Checks available Mac sources, recovery ADB state, selected ESP hashes,
and an OBS photo. Never collects serials, account data, credentials or
complete disk/log images. Do not run if another agent uses the tablet.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone

HOME = Path.home()
BASE = HOME / "x910-build/27"
XWORK = HOME / "x910-work/ipados"
CAMERA = HOME / "Documents/PS4 Camera"
OUT_ROOT = None
ESP_FILENAMES = {
    "kernel": "kernel-ipados27.macho",
    "adt": "kernel-ipados27.macho.adt",
    "menu": "unixnu.toml",
    "addon": "kernel-ipados27.macho.gpuaddon",
    "trust": "kernel-ipados27.macho.trustcache",
}

def cmd(args, *, timeout=25, input=None, cwd=None):
    try:
        return subprocess.run(args, input=input, capture_output=True,
                              cwd=cwd, check=False, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None

def adb_path():
    options = [XWORK / "tools/platform-tools/adb",
               HOME / "Library/Android/sdk/platform-tools/adb",
               Path("/usr/local/bin/adb"), Path("/opt/homebrew/bin/adb")]
    found = shutil.which("adb")
    if found:
        options.insert(0, Path(found))
    for p in options:
        if p.is_file() and os.access(p, os.X_OK):
            v = cmd([str(p), "version"], timeout=12)
            if v is not None and v.returncode == 0:
                return str(p)
    return None


def capture_photo(destination, camera=CAMERA):
    python = camera / ".venv/bin/python"
    helper = camera / "obs_shot.py"
    if not python.is_file() or not helper.is_file():
        return False
    pending = destination.with_suffix(".pending.png")
    try:
        for attempt in range(3):
            if attempt:
                time.sleep(2)
            pending.unlink(missing_ok=True)
            result = cmd([str(python), str(helper), str(pending)], cwd=camera, timeout=6)
            if result is None or result.returncode or not pending.is_file():
                continue
            with pending.open("rb") as file:
                header = file.read(24)
            if (len(header) == 24 and header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                    and int.from_bytes(header[16:20], "big") >= 320
                    and int.from_bytes(header[20:24], "big") >= 240):
                pending.replace(destination)
                return True
        return False
    finally:
        pending.unlink(missing_ok=True)

def scalar(target, command, max_len=80):
    r = cmd([*target, "shell", command], timeout=18)
    if r is None or r.returncode:
        return None
    s = r.stdout.decode(errors="replace").strip()
    return s[:max_len] if re.fullmatch(r"[a-zA-Z0-9_.:/ -]{1,80}", s) else None

def recovery_details(adb):
    report = {"contacted": False, "state": "unknown"}
    r = cmd([adb, "devices"], timeout=15)
    if r is None or r.returncode:
        report["error"] = "adb devices failed"
        return report
    raw = r.stdout.decode(errors="replace")
    devices = []
    for ln in raw.splitlines()[1:]:
        parts = ln.split()
        if len(parts) >= 2 and parts[1] in {"device", "recovery", "offline", "unauthorized", "sideload"}:
            devices.append((parts[0], parts[1]))
    states = [state for _, state in devices]
    report["connected_count"] = len(states)
    report["states"] = states
    if len(states) != 1 or states[0] != "recovery":
        report["state"] = "no_single_recovery_device"
        return report
    target = [adb, "-s", devices[0][0]]
    report["contacted"] = True
    # ro.product.model belongs to the recovery image and can report SM-X710.
    report["boot_model"] = scalar(target, "getprop ro.boot.em.model")
    if report["boot_model"] != "SM-X910":
        report["state"] = "unexpected_recovery_device"
        return report
    report["state"] = "recovery"
    report["twrp_version"] = scalar(target, "getprop ro.twrp.version")
    report["device_codename"] = scalar(target, "getprop ro.product.device")
    report["battery_percent"] = scalar(target, "cat /sys/class/power_supply/battery/capacity")
    # Size checks only; never touch a whole image, userdata, or another OS.
    for key, device in (("esp", "/dev/block/sda36"), ("ipadosroot", "/dev/block/sda37")):
        part = "unixnuesp" if key == "esp" else key
        size = scalar(target, f'test "$(readlink -f /dev/block/by-name/{part})" = {device}'
                              f' && blockdev --getsize64 {device}')
        report[key + "_bytes"] = int(size) if size and size.isdecimal() else None

    # Use a read-only mount and record SHA256 of fixed, known ESP files.
    # The mount directory is in TWRP's RAM tmpfs, never on the tablet disk.
    script = """set -eu
test "$(getprop ro.boot.em.model)" = SM-X910
test "$(readlink -f /dev/block/by-name/unixnuesp)" = /dev/block/sda36
test -b /dev/block/sda36
P=/tmp/x910-github-preflight
mkdir -p "$P"
# Do not stack mounts. A prior version exited while cwd was inside "$P",
# making its trap's umount return EBUSY and leaving sda36 mounted RO.
if grep -q " $P " /proc/mounts; then
  echo "X910_PREEXISTING_RO_MOUNT" >&2
  exit 94
fi
mount -t vfat -o ro /dev/block/sda36 "$P"
trap 'cd /; umount "$P" >/dev/null 2>&1 || true' EXIT
cd "$P"
for p in EFI/UniXNU/unixnu.toml EFI/UniXNU/X910/kernel-ipados27.macho EFI/UniXNU/X910/kernel-ipados27.macho.adt EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon EFI/UniXNU/X910/kernel-ipados27.macho.trustcache; do
  if test -f "$p"; then
    d=$(sha256sum "$p" | cut -d ' ' -f 1)
    printf '%s %s\\n' "$p" "$d"
  else
    printf '%s MISSING\\n' "$p"
  fi
done
# Explicitly leave the filesystem before unmounting. A cwd inside this
# mountpoint previously kept it busy even after the shell exited.
cd /
umount "$P"
trap - EXIT
"""
    # ADB joins shell arguments. Pass the multiline program on stdin intact.
    r = cmd([*target, "shell", "-T", "sh", "-s"], input=script.encode(), timeout=100)
    if r is None:
        report["esp_probe"] = "error_or_timeout"
    elif r.returncode:
        report["esp_probe"] = "failed_readonly_mount_or_hash"
    else:
        hashes = {}
        for line in r.stdout.decode(errors="replace").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0].startswith("EFI/UniXNU/") and (
                    re.fullmatch("[0-9a-f]{64}", parts[1]) or parts[1] == "MISSING"):
                hashes[parts[0].split("/")[-1]] = parts[1]
        report["esp_probe"] = "ok" if hashes.keys() == set(ESP_FILENAMES.values()) else "incomplete"
        report["esp_hashes"] = hashes
    return report

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    info = {
        "schema": 1, "mode": "services_preflight",
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": {"os": platform.mac_ver()[0], "arch": platform.machine()},
        "tablet_modified": False,
        "local_checks": {},
    }
    paths = {
        "device_worktree": BASE / "UniXNU-x910-ipados27",
        "unixnu_worktree": BASE / "UniXNU-ipados27",
        "sheng_worktree": BASE / "UniXNU-sheng-ipados27",
        "common_worktree": BASE / "UniXNU-sm8550-common-ipados27",
        "published_repo": BASE / "publish/UniXNU-x910",
        "payload_use28": BASE / "x910-payload/use28k",
        "payload_approved_marker": BASE / "x910-payload/use28k/APPROVED",
        "restore_script": BASE / "x910-payload/rounds/restore-use2.sh",
        "obs_helper": CAMERA / "obs_shot.py",
    }
    info["local_checks"]["paths_exist"] = {k: v.exists() for k, v in paths.items()}
    du = shutil.disk_usage(str(HOME))
    info["local_checks"]["home_free_gb"] = round(du.free / 1e9, 2)
    # Snapshot of the recovery UI, only if the known OBS integration is present.
    info["camera"] = {"capture_ok": capture_photo(a.out / "recovery-photo.png")}
    adb = adb_path()
    if adb:
        info["adb"] = recovery_details(adb)
    else:
        info["adb"] = {"contacted": False, "error": "adb unavailable"}
    (a.out / "report.json").write_text(json.dumps(info, indent=2) + "\n")
    a = info["adb"]
    print("X910 preflight: state", a.get("state"), "ESP", a.get("esp_probe"),
          "camera", info["camera"]["capture_ok"])
    if a.get("state") != "recovery":
        raise SystemExit(2)

if __name__ == "__main__":
    main()
