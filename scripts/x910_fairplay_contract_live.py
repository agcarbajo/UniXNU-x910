#!/usr/bin/env python3
"""Read-only Apple launchd contract audit for the original fairplayd.A2 on use28.

Do not inspect DRM logic or change launchd flags, identities, Apple binaries,
credentials or device partitions. Reuses approved use28 boot/rollback gates.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import plistlib
import re
import subprocess
import time

import x910_services_live as base
from x910_ams_observe import permitted_boot, try_rescue, clock_is_valid

PATHS = tuple(
    directory + "/" + name
    for directory in ("/System/Library/LaunchDaemons", "/System/Library/LaunchAgents")
    for name in ("com.apple.fairplayd.A2.plist", "com.apple.fairplayd.plist")
)
PROCESSES = ("fairplayd.A2", "fairplaydeviceidentityd", "adid",
             "amsaccountsd", "appstored", "itunesstored")
MAX_PLIST = 131072
EVENT_CLASSES = {
    "spawn": re.compile(r"spawn(?:ed|ing)?|starting|launching", re.I),
    "exit": re.compile(r"exit(?:ed|ing)?|status 0x|exited with|termination", re.I),
    "inactive": re.compile(r"inactive|unloaded|not running", re.I),
    "throttle": re.compile(r"throttl|respawn|relaunch|restart", re.I),
    "xpc": re.compile(r"mach-lookup|xpc|bootstrap|service lookup", re.I),
}
TARGET = re.compile(r"fairplayd(?:\\.A2)?|com\\.apple\\.fairplayd", re.I)


def parse_contract(data):
    """Extract documented launchd lifecycle keys, not executable/DRM contents."""
    if not isinstance(data, bytes) or len(data) > MAX_PLIST:
        return {"valid": False}
    try:
        obj = plistlib.loads(data)
    except (ValueError, TypeError, plistlib.InvalidFileException):
        return {"valid": False}
    if not isinstance(obj, dict):
        return {"valid": False}
    keep = obj.get("KeepAlive")
    if isinstance(keep, bool):
        keep_mode = "true" if keep else "false"
        keep_conditions = []
    elif isinstance(keep, dict):
        keep_mode = "conditional"
        keep_conditions = sorted(k for k in keep if k in
            ("SuccessfulExit", "Crashed", "NetworkState", "PathState",
             "OtherJobEnabled", "OtherJobActive"))
    else:
        keep_mode, keep_conditions = "absent", []
    mach = obj.get("MachServices")
    services = mach if isinstance(mach, dict) else {}
    program = obj.get("Program")
    argv = obj.get("ProgramArguments")
    executable = (argv[0] if isinstance(argv, list) and argv
                  and isinstance(argv[0], str) else program)
    throttle = obj.get("ThrottleInterval")
    return {
        "valid": True,
        "label": obj.get("Label") if obj.get("Label") in
                 ("com.apple.fairplayd.A2", "com.apple.fairplayd") else "other",
        "program_basename": (executable.rsplit("/", 1)[-1]
                             if isinstance(executable, str) else None),
        "run_at_load": obj.get("RunAtLoad") is True,
        "keep_alive": keep_mode,
        "keep_alive_condition_keys": keep_conditions,
        "mach_service_names": sorted(
            name for name in services if isinstance(name, str)
            and re.fullmatch(r"com\\.apple\\.[A-Za-z0-9_.-]{1,100}", name)
        )[:12],
        "mach_services_total": len(services),
        "has_sockets": bool(obj.get("Sockets")),
        "on_demand": obj.get("OnDemand") if isinstance(obj.get("OnDemand"), bool) else None,
        "launch_only_once": obj.get("LaunchOnlyOnce") is True,
        "throttle_seconds": throttle if isinstance(throttle, int)
                             and not isinstance(throttle, bool)
                             and 0 <= throttle <= 3600 else None,
        "process_type": obj.get("ProcessType") if obj.get("ProcessType")
                        in ("Interactive", "Adaptive", "Background", "Standard") else None,
    }


def read_plist(host, path, out_dir):
    if path not in PATHS:
        return {"read": False}
    tmp = out_dir / ("private-fp-" + str(PATHS.index(path)) + ".plist")
    try:
        done = subprocess.run(
            ["/usr/bin/python3", str(base.REMOTE), "--host", host,
             "--out", str(tmp), "cat " + path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=40, check=False)
        if done.returncode != 0 or not tmp.is_file():
            return {"read": False}
        if tmp.is_symlink() or tmp.stat().st_size > MAX_PLIST:
            return {"read": False, "reason": "size_or_link"}
        return {"read": True, "bytes": tmp.stat().st_size,
                "contract": parse_contract(tmp.read_bytes())}
    except (OSError, subprocess.TimeoutExpired):
        return {"read": False, "reason": "transport"}
    finally:
        tmp.unlink(missing_ok=True)


def summarize_oslog(raw):
    """Categorize bounded native log text, never publish message bodies."""
    counts = Counter()
    if not isinstance(raw, str):
        return {}
    for line in raw.splitlines()[:400]:
        if not TARGET.search(line):
            continue
        counts["target_mentions"] += 1
        for label, pattern in EVENT_CLASSES.items():
            if pattern.search(line):
                counts[label] += 1
    return dict(counts)


def query(host, cmd):
    ok, _, raw = base.remote_call(cmd, host=host, timeout=42)
    return {"transport_ok": ok, "events": summarize_oslog(raw)}


def alive(host, proc):
    ok, _, raw = base.remote_call("alive " + proc, host=host, timeout=24)
    relevant = [line.lower() for line in (raw or "").splitlines()
                if ("alive " + proc.lower()) in line.lower()]
    return {"query_ok": ok, "absent": any("none" in line for line in relevant),
            "matched_lines": len(relevant)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    report = {"schema": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
              "status": "initializing", "boot_attempted": False,
              "device_partitions_modified": False, "credentials_used": False,
              "recovery_verified": False, "plists": {}, "snapshots": {},
              "events": {}, "photos": {}}
    host = None
    binary = base.adb()
    try:
        report["preflight"] = permitted_boot(binary)
        if not report["preflight"].get("ok"):
            report["status"] = "ABORT_preflight"
            return
        outcome = base.run([binary, "reboot"], timeout=20)
        if outcome is None or outcome.returncode:
            report["status"] = "ABORT_reboot"
            return
        report["boot_attempted"] = True
        for _ in range(23):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=25)
            if ok:
                host = ip
                break
        if not host:
            report["status"] = "ABORT_no_authenticated_helper"
            return
        base.remote_call("waitready 90", host=host, timeout=112)
        for _ in range(8):
            if clock_is_valid(host):
                break
            time.sleep(10)
        report["clock_valid"] = clock_is_valid(host)
        for path in PATHS:
            report["plists"][path] = read_plist(host, path, args.out)
        ok, _, disabled = base.remote_call("jobs fairplay", host=host, timeout=25)
        report["disabled_list"] = {
            "query_ok": ok, "target_mentioned": bool(TARGET.search(disabled or "")),
            "disable_flag_observed": bool(re.search(
                r"com\\.apple\\.fairplayd\\.A2=(?:YES|true|1)\\b", disabled or "", re.I)),
        }
        report["snapshots"]["before"] = {name: alive(host, name) for name in PROCESSES}
        report["events"]["before"] = query(host, "oslog 10 launchd,fairplayd.A2 120 120")
        base.remote_call("homebutton", host=host, timeout=25)
        report["appstore_command_ok"] = base.remote_call(
            "open-fbs com.apple.AppStore", host=host, timeout=35)[0]
        time.sleep(18)
        base.photo("fairplay-contract-appstore", report)
        report["snapshots"]["appstore"] = {name: alive(host, name) for name in PROCESSES}
        report["events"]["appstore"] = query(
            host, "oslog 10 launchd,fairplayd.A2,AppStore 120 120")
        base.remote_call("homebutton", host=host, timeout=25)
        report["music_command_ok"] = base.remote_call(
            "open-fbs com.apple.Music", host=host, timeout=35)[0]
        time.sleep(24)
        base.photo("fairplay-contract-music", report)
        report["snapshots"]["music"] = {name: alive(host, name) for name in PROCESSES}
        report["events"]["music"] = query(
            host, "oslog 10 launchd,fairplayd.A2,Music 120 120")
        report["status"] = "COMPLETE"
    except Exception as exc:
        report["status"] = "ERROR_" + type(exc).__name__
    finally:
        if report["boot_attempted"] and binary:
            if base.adb_state(binary) == "recovery":
                report["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=28)
                    report["reboot_requested"] = ok
                    if not ok:
                        report["rescue_attempt"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(binary, seconds=260)
        (args.out / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        print("FairPlay launchd contract:", report["status"],
              "TWRP", report["recovery_verified"], flush=True)


if __name__ == "__main__":
    main()
