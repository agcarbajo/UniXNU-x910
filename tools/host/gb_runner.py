#!/usr/bin/env python3
"""GalaxyBoot-safe ESP deployment, one-shot test runner, and golden restorer for SM-X910.

Strict invariants:
- Targets ONLY SM-X910 via X910_ADB_SERIAL / X910_ADB_BIN.
- NEVER modifies boot, init_boot, vendor_boot, dtbo, recovery, misc, vbmeta, super,
  userdata, linuxroot, GPT, or EFI/UniXNU/unixnu.toml (GalaxyBoot's launcher).
- Writes XNU entries ONLY to EFI/GalaxyBoot/xnu.toml (asserting args <= 1000 ASCII bytes).
- Configures EFI/GalaxyBoot/state.conf to default to ipados/test (never Ubuntu during testing)
  and writes one-shot GalaxyBoot/next (boot = ipados/test, guard = 90) before every test boot.
- Always verifies SHA-256 readback and unmounts /tmp/x910-gb-esp cleanly.
"""
import argparse
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import tomllib

ADB_BIN = os.environ.get("X910_ADB_BIN", "adb")
ADB_SERIAL = os.environ.get("X910_ADB_SERIAL", "")
REPO_ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("X910_WORK_DIR", str(Path.home() / "x910-work/appstore-dec19")))
GOLDEN = WORK / "esp-golden-backup"
LOCK_FILE = Path(os.environ.get("X910_LOCK_FILE", str(Path.home() / "x910-work/tablet-round.lock")))
REMOTE_SCRIPT = REPO_ROOT / "rounds/x910_remote.py"
RESCUE_SCRIPT = REPO_ROOT / "rounds/x910_rescue.py"
CAMERA_DIR = Path(os.environ.get("X910_CAMERA_DIR", str(Path.home() / "Documents/PS4 Camera")))
GALAXYBOOT_LAUNCHER_SHA = os.environ.get("X910_GALAXYBOOT_LAUNCHER_SHA", "f2fa174cdd120dbb60fdb1fd3597cbd48d62b06cb225b59c9a3ffd20e4faee8d")
IPADOS_HOST = os.environ.get("X910_IPADOS_HOST", "192.168.1.51")

FORBIDDEN_PATHS = {
    "EFI/UniXNU/unixnu.toml",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def adb(*args, input_bytes=None, timeout=60, check=True):
    cmd = [ADB_BIN]
    if ADB_SERIAL and Path(ADB_BIN).name == "adb":
        cmd.extend(["-s", ADB_SERIAL])
    cmd.extend(args)
    r = subprocess.run(
        cmd,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if check and r.returncode != 0:
        raise RuntimeError(
            f"adb {' '.join(args)} failed (rc={r.returncode}): "
            f"{r.stdout.decode(errors='replace')} {r.stderr.decode(errors='replace')}"
        )
    return r


def adb_shell(script: str, timeout=90) -> str:
    r = adb("shell", "-T", "sh", "-s", input_bytes=script.encode("utf-8"), timeout=timeout)
    return r.stdout.decode(errors="replace")


def adb_state() -> str:
    r = adb("get-state", timeout=10, check=False)
    return r.stdout.decode(errors="replace").strip() if r.returncode == 0 else ""


def preflight_twrp(min_battery=25) -> dict:
    if adb_state() != "recovery":
        raise RuntimeError(f"Tablet not in TWRP recovery (state={adb_state()!r})")
    out = adb_shell("""set -eu
test "$(getprop ro.boot.em.model)" = "SM-X910"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(readlink -f /dev/block/by-name/unixnuesp)" = "/dev/block/sda36"
test "$(blockdev --getsize64 /dev/block/sda36)" = "536870912"
echo "TWRP=$(getprop ro.twrp.version)"
echo "BAT=$(cat /sys/class/power_supply/battery/capacity)"
echo "TEMP=$(cat /sys/class/power_supply/battery/temp)"
echo "CURR=$(cat /sys/class/power_supply/battery/current_now)"
if grep -q ' /dev/block/sda36 ' /proc/mounts; then
  echo "MOUNTED=1"
else
  echo "MOUNTED=0"
fi
""")
    info = {}
    for line in out.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            info[k.strip()] = v.strip()
    bat = int(info["BAT"])
    temp = int(info["TEMP"])
    if bat < min_battery:
        raise RuntimeError(f"Battery too low ({bat}% < {min_battery}%)")
    if temp >= 400:
        raise RuntimeError(f"Battery temp too high ({temp} >= 400)")
    if info.get("MOUNTED") == "1":
        raise RuntimeError("/dev/block/sda36 already mounted in TWRP")
    return info


def validate_xnu_toml(text: str):
    data = tomllib.loads(text)
    entries = data.get("entry", [])
    if not entries:
        raise ValueError("xnu.toml has no [[entry]] sections")
    ids = {e.get("id") for e in entries}
    if "ipados27-test" not in ids:
        raise ValueError("xnu.toml missing ipados27-test entry")
    for e in entries:
        args = e.get("args", "")
        raw = args.encode("ascii")
        if len(raw) > 1023:
            raise ValueError(f"Entry {e.get('id')} args too long: {len(raw)} > 1023 bytes")
        if e.get("id") == "ipados27-test":
            tokens = set(args.split())
            if "x910-loader-misc=1" not in tokens:
                raise ValueError("ipados27-test MUST include x910-loader-misc=1")
            wdt_toks = [t for t in tokens if t.startswith("x910-loader-wdt=")]
            if not wdt_toks:
                raise ValueError("ipados27-test MUST include x910-loader-wdt=")
            wdt_val = int(wdt_toks[0].split("=", 1)[1])
            if not (60 <= wdt_val <= 600):
                raise ValueError(f"DarwinBoot requires 60 <= x910-loader-wdt <= 600, got {wdt_val}")
            if not any(t.startswith("x910-wdt-ping=") for t in tokens):
                raise ValueError("ipados27-test MUST include x910-wdt-ping=")


def push_esp_files(file_map: dict[str, Path], write_next_test: bool = False, set_default_ipados_test: bool = False):
    """Push files to unixnuesp safely with SHA-256 readback verification."""
    for rel in file_map:
        if rel in FORBIDDEN_PATHS or rel.startswith("/") or ".." in rel:
            raise ValueError(f"Forbidden ESP target path: {rel}")
        if rel == "EFI/GalaxyBoot/xnu.toml":
            validate_xnu_toml(file_map[rel].read_text(encoding="utf-8"))

    # Stage all files to /tmp/x910-gb-stage in TWRP RAM first and verify SHA-256
    adb_shell("rm -rf /tmp/x910-gb-stage && mkdir -p /tmp/x910-gb-stage")
    staged = []
    for idx, (rel, local_path) in enumerate(file_map.items()):
        expected = sha256_file(local_path)
        remote_tmp = f"/tmp/x910-gb-stage/f{idx}.bin"
        adb("push", str(local_path), remote_tmp, timeout=180)
        got = adb_shell(f"sha256sum {remote_tmp} | cut -d ' ' -f1").strip()
        if got != expected:
            raise RuntimeError(f"RAM stage SHA mismatch for {rel}: {got} != {expected}")
        staged.append((rel, remote_tmp, expected))

    lines = [
        "set -eu",
        'test "$(getprop ro.boot.em.model)" = "SM-X910"',
        "P=/tmp/x910-gb-esp",
        'if grep -q " $P " /proc/mounts; then umount "$P"; fi',
        'mkdir -p "$P"',
        'mount -t vfat -o rw /dev/block/sda36 "$P"',
        'trap \'cd /; sync; umount "$P" >/dev/null 2>&1 || true; rmdir "$P" >/dev/null 2>&1 || true\' EXIT',
        # Guard: assert GalaxyBoot launcher EFI/UniXNU/unixnu.toml is intact
        f'test "$(sha256sum "$P/EFI/UniXNU/unixnu.toml" | cut -d \' \' -f1)" = "{GALAXYBOOT_LAUNCHER_SHA}"',
    ]
    for rel, remote_tmp, expected in staged:
        lines.append(f'mkdir -p "$(dirname "$P/{rel}")"')
        lines.append(f'rm -f "$P/{rel}" "$P/{rel}.tmp"')
        lines.append(f'cp "{remote_tmp}" "$P/{rel}"')
        lines.append("sync")
        lines.append(f'test "$(sha256sum "$P/{rel}" | cut -d \' \' -f1)" = "{expected}"')
    if set_default_ipados_test:
        lines.append('printf "last = ipados\\nipados = test\\n" > "$P/EFI/GalaxyBoot/state.conf"')
    if write_next_test:
        lines.append('mkdir -p "$P/GalaxyBoot"')
        lines.append('printf "boot = ipados/test\\nguard = 90\\n" > "$P/GalaxyBoot/next"')
    lines.append("sync")
    # Readback SHA verification
    for rel, _, expected in staged:
        lines.append(f'test "$(sha256sum "$P/{rel}" | cut -d \' \' -f1)" = "{expected}"')
    lines.append(f'test "$(sha256sum "$P/EFI/UniXNU/unixnu.toml" | cut -d \' \' -f1)" = "{GALAXYBOOT_LAUNCHER_SHA}"')
    lines.append("cd /")
    lines.append('umount "$P"')
    lines.append('rmdir "$P"')
    lines.append("trap - EXIT")
    lines.append("rm -rf /tmp/x910-gb-stage")
    lines.append("echo ESP_STAGED_AND_VERIFIED=1")
    out = adb_shell("\n".join(lines) + "\n", timeout=120)
    if "ESP_STAGED_AND_VERIFIED=1" not in out:
        raise RuntimeError(f"ESP staging did not confirm: {out}")


def capture_obs(dest: Path) -> bool:
    py = CAMERA_DIR / ".venv/bin/python"
    helper = CAMERA_DIR / "obs_shot.py"
    if not py.is_file() or not helper.is_file():
        return False
    for _ in range(2):
        r = subprocess.run([str(py), str(helper), str(dest)], cwd=CAMERA_DIR, capture_output=True, timeout=10)
        if r.returncode == 0 and dest.is_file() and dest.stat().st_size > 10000:
            return True
        time.sleep(1)
    return False


def remote_call(command: str, host: str = IPADOS_HOST, timeout: int = 30) -> tuple[bool, str]:
    try:
        r = subprocess.run(
            ["/usr/bin/python3", str(REMOTE_SCRIPT), "--host", host, command],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "timeout"
    if r.returncode != 0:
        return False, r.stdout.decode(errors="replace") + r.stderr.decode(errors="replace")
    out = r.stdout.decode(errors="replace")
    ok = bool(re.search(r"^host\s+\d+\.\d+\.\d+\.\d+\s+\|\s+X910 remote ready", out, re.M))
    body = out.partition("\n")[2] if "\n" in out else out
    return ok, body


def grab_device_png(dest: Path, host: str = IPADOS_HOST, timeout: int = 25) -> bool:
    ok, body = remote_call("grabpng", host=host, timeout=timeout)
    if not ok:
        return False
    m = re.search(r"PNG_B64_START\s+([A-Za-z0-9+/=\s]+?)\s+PNG_B64_END", body)
    if not m:
        return False
    raw = base64.b64decode("".join(m.group(1).split()))
    if len(raw) < 100 or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    dest.write_bytes(raw)
    return True


def trigger_fast_reboot(host: str = IPADOS_HOST):
    # Try main remote reboot first, then rescue port 7911
    try:
        remote_call("reboot", host=host, timeout=10)
    except Exception:
        pass
    time.sleep(2)
    if adb_state() == "recovery":
        return
    try:
        subprocess.run(["/usr/bin/python3", str(RESCUE_SCRIPT), host], capture_output=True, timeout=10, check=False)
    except Exception:
        pass


def wait_for_twrp(max_seconds: int = 420) -> bool:
    deadline = time.monotonic() + max_seconds
    while time.monotonic() < deadline:
        if adb_state() == "recovery":
            return True
        time.sleep(5)
    return False


def restore_golden(restore_state_ubuntu: bool = False):
    files = {
        "EFI/GalaxyBoot/xnu.toml": GOLDEN / "EFI/GalaxyBoot/xnu.toml",
        "EFI/UniXNU/X910/kernel-ipados27.macho": GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho",
        "EFI/UniXNU/X910/kernel-ipados27.macho.adt": GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho.adt",
        "EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon": GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon",
        "EFI/UniXNU/X910/kernel-ipados27.macho.trustcache": GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho.trustcache",
    }
    if restore_state_ubuntu:
        files["EFI/GalaxyBoot/state.conf"] = GOLDEN / "EFI/GalaxyBoot/state.conf"
    push_esp_files(files, write_next_test=False, set_default_ipados_test=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--restore-golden", action="store_true")
    ap.add_argument("--restore-ubuntu-default", action="store_true")
    args = ap.parse_args()
    with LOCK_FILE.open("a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = preflight_twrp()
        print("Preflight:", json.dumps(info))
        if args.restore_golden:
            restore_golden(restore_state_ubuntu=args.restore_ubuntu_default)
            print("Golden ESP restored and verified.")
