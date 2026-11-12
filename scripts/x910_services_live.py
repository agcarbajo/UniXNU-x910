#!/usr/bin/env python3
"""One bounded signed-out Apple Services smoke-test on approved X910 use28.

Never alters the ESP, iPadOS root, credentials, keychains, launchd settings
or installed binaries. Uses only the approved use28 boot and the existing
authenticated 7910 helper. It attempts to return to TWRP after the test.
Any preflight disagreement aborts before reboot.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HOME = Path.home()
ROOT = HOME / "x910-build/27"
P = ROOT / "x910-payload"
IPAD_ROOT = Path("/Volumes/DATA/Proyectos/x910/iPad OS")
OUT = None
CAM = HOME / "Documents/PS4 Camera"
REMOTE = ROOT / "publish/UniXNU-x910/rounds/x910_remote.py"

# Captured on the real device by preflight 2026-11-12, not inferred.
EXPECTED = {
    "kernel": "a039b4e3c5bdd073be4557bdfe690f9ba98f0381a0e041f755bfc66205c509ad",
    "adt": "cbd68793a95744039e8c50dc954290729e86269fa11c3b5eaf6b74049c711185",
    "menu": "a0ae121f371c3ecf6b2acb9ac966ecbfb4dc588979c650747edf972b1e3d8b0a",
    "addon": "fb867b829e6cd6c2bb3255a82ded1c4950660286f5d3552007ae85453a5228f4",
    "trust": "707d5f3713fdd5c8ff63c2e522b056e95ba7d7706dd8d5a66438c8036f9d53f6",
}

def run(args, timeout=30, cwd=None):
    try:
        return subprocess.run(args, capture_output=True, check=False,
                              timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired):
        return None

def adb():
    choices = [
        HOME / "x910-work/ipados/tools/platform-tools/adb",
        HOME / "Library/Android/sdk/platform-tools/adb",
        Path("/usr/local/bin/adb")]
    for p in choices:
        if p.is_file() and os.access(str(p), os.X_OK):
            return str(p)
    return None

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            part = f.read(2**20)
            if not part:
                break
            h.update(part)
    return h.hexdigest()

def local_matches():
    files = {
        "kernel": [P / "use28k/kernel.macho"],
        "adt": [P / "use28k/kernel.macho.adt"],
        "menu": [IPAD_ROOT / "config/x910-ufs-root-v193-ipados27-use28.toml",
                 HOME / "x910-work/ipados/config/x910-ufs-root-v193-ipados27-use28.toml"],
        "addon": [P / "iris10a/kernel.macho.gpuaddon", P / "use28k/kernel.macho.gpuaddon"],
        "trust": [P / "iris10a/kernel.macho.trustcache", P / "use28k/kernel.macho.trustcache"],
    }
    matches = {}
    for name, options in files.items():
        matches[name] = any(p.is_file() and sha(p) == EXPECTED[name] for p in options)
    return matches

def adb_state(binary):
    r = run([binary, "devices"], timeout=20)
    if r is None or r.returncode:
        return None
    states = [line.split()[1] for line in r.stdout.decode(errors="replace").splitlines()[1:]
              if len(line.split()) >= 2]
    return states[0] if len(states) == 1 else None

def twrp_report(binary):
    checks = {}
    for key, args in {
        "version": ["shell", "getprop", "ro.twrp.version"],
        "battery": ["shell", "cat", "/sys/class/power_supply/battery/capacity"],
    }.items():
        p = run([binary, *args], timeout=18)
        s = p.stdout.decode(errors="replace").strip() if p and p.returncode == 0 else ""
        checks[key] = s[:30] if re.fullmatch(r"[a-zA-Z0-9_.-]{1,30}", s) else None
    script = """set -eu
P=/tmp/x910-gh-verify
mkdir -p "$P"
mount -t vfat -o ro /dev/block/sda36 "$P"
trap 'umount "$P" >/dev/null 2>&1 || true' EXIT
sha256sum "$P/EFI/UniXNU/X910/kernel-ipados27.macho"
sha256sum "$P/EFI/UniXNU/X910/kernel-ipados27.macho.adt"
sha256sum "$P/EFI/UniXNU/unixnu.toml"
sha256sum "$P/EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon"
sha256sum "$P/EFI/UniXNU/X910/kernel-ipados27.macho.trustcache"
"""
    r = run([binary, "shell", "sh", "-c", script], timeout=110)
    order = ["kernel", "adt", "menu", "addon", "trust"]
    got = []
    if r is not None and r.returncode == 0:
        got = [m.group(1) for ln in r.stdout.decode(errors="replace").splitlines()
               if (m := re.match(r"^([0-9a-f]{64})\s", ln))]
    checks["esp_all_match"] = len(got) == len(order) and all(
        got[i] == EXPECTED[order[i]] for i in range(len(order)))
    return checks

def other_round_active():
    p = run(["/bin/ps", "-axo", "command"], timeout=15)
    if p is None or p.returncode:
        return True
    names = p.stdout.decode(errors="replace").splitlines()
    needle = re.compile(r"(?:/rounds/)(?:window\d+|chain-[a-z0-9-]+|round\.sh|restore-use2\.sh)")
    return any(needle.search(x) for x in names if "x910_services_live.py" not in x)

def photo(name, report):
    photo_path = OUT / (name + ".png")
    exe = CAM / ".venv/bin/python"
    script = CAM / "obs_shot.py"
    if not exe.is_file() or not script.is_file():
        report["photos"][name] = False
        return
    p = run([str(exe), str(script), str(photo_path)], cwd=CAM, timeout=25)
    report["photos"][name] = bool(
        p is not None and p.returncode == 0 and photo_path.is_file()
        and photo_path.stat().st_size > 100)

def remote_call(command, *, host=None, timeout=35):
    argv = ["/usr/bin/python3", str(REMOTE)]
    if host is not None:
        argv.extend(["--host", host])
    argv.append(command)
    p = run(argv, timeout=timeout)
    if p is None or p.returncode:
        return False, None, None
    out = p.stdout.decode(errors="replace")
    found = re.search(r"^host\s+(\d+\.\d+\.\d+\.\d+)\s+\|\s+X910 remote ready", out, re.M)
    if found is None:
        return False, None, None
    return True, found.group(1), out

def brief_alive(out, term):
    # A status only, no PID, phone identifiers or raw log text.
    lines = [ln for ln in out.splitlines() if term.lower() in ln.lower()]
    return {"response_lines": len(lines), "mentions_none": any("none" in l.lower() for l in lines)}

def wait_recovery(binary, seconds=200):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if adb_state(binary) == "recovery":
            return True
        time.sleep(12)
    return False

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mode", choices=("storefront", "settings_fairplay", "settings_login_ui"), default="storefront")
    args = p.parse_args()
    global OUT
    OUT = args.out
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "schema": 2, "mode": args.mode,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "photos": {}, "boot_attempted": False, "tablet_partitions_written": False,
        "login_attempted": False, "actions": [],
    }
    def mark(state):
        report["actions"].append(state)
        print("X910 baseline:", state, flush=True)

    try:
        binary = adb()
        if not binary or adb_state(binary) != "recovery":
            mark("ABORT: no single TWRP recovery device")
            return
        if other_round_active():
            mark("ABORT: another X910 round appears active")
            return
        report["twrp"] = twrp_report(binary)
        report["local_matches"] = local_matches()
        report["approved_marker"] = (P / "use28k/APPROVED").is_file()
        free_gb = round(shutil.disk_usage(str(HOME)).free / 1e9, 2)
        report["host_free_gb"] = free_gb
        if (not report["approved_marker"] or
            free_gb < 5 or
            not report["twrp"]["version"] or
            int(report["twrp"].get("battery") or 0) < 20 or
            not report["twrp"]["esp_all_match"] or
            not all(report["local_matches"].values())):
            mark("ABORT: use28 local/ESP preflight mismatch")
            return
        if not REMOTE.is_file() or not (HOME / "x910-work/remote-token").is_file():
            mark("ABORT: remote helper client/credential unavailable")
            return
        photo("twrp-before", report)
        mark("Verified use28 ESP and local hashes; rebooting approved iPadOS")
        report["boot_attempted"] = True
        rb = run([binary, "reboot"], timeout=20)
        if rb is None or rb.returncode:
            mark("ADB reboot command failed")
            return
        host = None
        for _ in range(22):
            time.sleep(14)
            ok, newhost, response = remote_call("alive SpringBoard", timeout=25)
            if ok:
                host = newhost
                report["springboard"] = brief_alive(response, "SpringBoard")
                mark("Authenticated X910 helper available in iPadOS")
                break
        photo("ios-first", report)
        if not host:
            mark("No TCP 7910 helper before boot window expired")
            report["return_to_recovery"] = "unverified_no_remote"
            return
        # Request UI readiness before using foreground-app automation.
        ok, _, _ = remote_call("waitready 90", host=host, timeout=112)
        report["ui_ready_command"] = ok
        for term in ["fairplayd.A2", "adid", "amsaccountsd", "appstored", "itunesstored", "akd"]:
            ok, _, out = remote_call("alive " + term, host=host, timeout=20)
            report.setdefault("processes", {})[term] = (
                {"command_ok": True, **brief_alive(out, term)} if ok else {"command_ok": False})
        ok, _, _ = remote_call("homebutton", host=host)
        # No sign-in, no credentials, no FairPlay internals or DRM workarounds.
        if args.mode == "settings_fairplay":
            probes = {
                "fairplay_iokit_service": "ioclass com_apple_driver_FairPlayIOKit",
                "fairplay_launchd_job": "jobs fairplay",
                "keystore_smoke": "kctest read",
            }
            for key, command in probes.items():
                probe_ok, _, output = remote_call(command, host=host, timeout=28)
                report.setdefault("service_probes", {})[key] = {
                    "command_ok": probe_ok,
                    "fairplay_mentioned": "fairplay" in (output or "").lower(),
                    "disabled_mentioned": "disabled" in (output or "").lower(),
                    "error_mentioned": any(e in (output or "").lower() for e in ("error", "failed")),
                }
            sequence = (
                ("com.apple.Preferences", "settings_account"),
                ("com.apple.AppStore", "appstore"),
                ("com.apple.Music", "music"),
            )
        elif args.mode == "settings_login_ui":
            sequence = (("com.apple.Preferences", "settings_account"),)
        else:
            sequence = (
                ("com.apple.AppStore", "appstore"),
                ("com.apple.Music", "music"),
            )
        for bundle, slug in sequence:
            ok, _, _ = remote_call("open-fbs " + bundle, host=host, timeout=30)
            report["apps_" + slug] = {"open_command_ok": ok}
            time.sleep(18 if slug == "settings_account" else
                       (26 if slug == "appstore" else 32))
            photo(slug + "-landing", report)
            if args.mode == "settings_login_ui" and slug == "settings_account":
                # Wait for initial Jan 1 / 1970 clock to recover over Wi-Fi.
                # Touch only the visible Apple Account banner; never enter data.
                time.sleep(55)
                photo("settings-clock-settled", report)
                remote_call("touchrot 0", host=host, timeout=20)
                tapped, _, _ = remote_call("tap 0.18 0.17", host=host, timeout=32)
                report["apple_account_banner_tap_command_ok"] = tapped
                time.sleep(20)
                photo("apple-account-login-20s", report)
                time.sleep(23)
                photo("apple-account-login-43s", report)
            name = ("Preferences" if slug == "settings_account" else
                    ("Music" if slug == "music" else "AppStore"))
            ok, _, _ = remote_call("alive " + name, host=host)
            report["apps_" + slug]["alive_query_ok"] = ok
            if args.mode == "settings_fairplay" and slug in ("music", "appstore"):
                ok2, _, resp = remote_call("alive fairplayd.A2", host=host, timeout=20)
                report["apps_" + slug]["fairplay_query_ok"] = ok2
                report["apps_" + slug]["fairplay_absent_when_queried"] = (
                    brief_alive(resp, "fairplayd.A2")["mentions_none"] if ok2 else None)
            remote_call("homebutton", host=host)
            time.sleep(4)
        ok, _, out = remote_call("https https://bag.itunes.apple.com/bag.xml", host=host, timeout=32)
        if ok and out:
            report["apple_public_bag"] = {
                "command_ok": True,
                "http_200_mentioned": ("200" in out),
            }
        else:
            report["apple_public_bag"] = {"command_ok": False}
        photo("ios-end", report)
        mark("Signed-out app smoke test complete; requesting return to TWRP")
        ok, _, _ = remote_call("reboot", host=host, timeout=24)
        report["reboot_to_recovery_requested"] = ok
        report["return_to_recovery"] = wait_recovery(binary)
        mark("TWRP returned" if report["return_to_recovery"] else "Return to TWRP not confirmed")
    except Exception as exc:
        mark("Error: " + type(exc).__name__ + " (see safe checks)")
    finally:
        (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print("X910 baseline: report saved", flush=True)

if __name__ == "__main__":
    main()
