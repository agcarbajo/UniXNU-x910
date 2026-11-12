#!/usr/bin/env python3
"""Recover a bounded set of recent OSLog tracev3 files from signed-out use28.

Read-only tablet operations; exports raw, potentially identifying diagnostics
ONLY into an owner-private Mac directory (mode 0700/0600). GitHub artifacts
receive inventory/hashes and one OBS photo, never tracev3 contents.

Do not launch if a second agent owns the tablet.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from datetime import datetime, timezone
import shutil

import x910_services_live as base
import x910_services_stack as stack
from x910_ams_observe import permitted_boot, clock_is_valid, try_rescue

TRACE_DIRS = [
    ("Persist", "/private/var/db/diagnostics/Persist"),
    ("Special", "/private/var/db/diagnostics/Special"),
    ("Signpost", "/private/var/db/diagnostics/Signpost"),
]
TIMESYNC_DIR = "/private/var/db/diagnostics/timesync"
VERSION_FILE = "/private/var/db/diagnostics/version.plist"
PRIVATE_BASE = base.HOME / "x910-work/ipados/ams-oslog-archives"
MAX_FILE = 20 * 1024 * 1024
MAX_TOTAL = 72 * 1024 * 1024
MAX_TRACE_FILES = 8
MAX_TIMESYNC_FILES = 3

def now():
    return datetime.now(timezone.utc).isoformat()

def list_recent(host, path, name_filter):
    ok, _, text = base.remote_call(
        "lsdir " + path + " " + name_filter, host=host, timeout=30)
    result = {"ok": ok, "entries": []}
    if not ok or not text:
        return result
    marker = "lsdir " + path + " " + name_filter + ":"
    row = next((ln for ln in text.splitlines() if marker in ln), None)
    if row is None:
        return result
    frags = row.split(" | ")
    if not frags or marker not in frags[0]:
        return result
    result["reported_total"] = int(
        (re.search(re.escape(marker) + r"\s+(\d+)", frags[0]) or ["", 0])[1])
    for f in frags[1:]:
        parts = f.strip().split()
        if len(parts) != 3:
            continue
        name, size, mtime = parts
        if not re.fullmatch(r"[A-Za-z0-9_.-]{4,128}", name):
            continue
        if name_filter == ".tracev3" and not name.endswith(".tracev3"):
            continue
        if not size.isdecimal():
            continue
        try:
            st = float(mtime)
        except ValueError:
            continue
        result["entries"].append({"name": name, "bytes": int(size),
                                   "mtime_utc_s": round(st)})
    return result

def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def fetch_file(host, remote_path, local_path, expected_max, reported_size=None):
    local_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.run(
            ["/usr/bin/python3", str(base.REMOTE), "--host", host,
             "--out", str(local_path), "cat " + remote_path],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
            timeout=150)
        if p.returncode or not local_path.is_file():
            return None
        size = local_path.stat().st_size
        if size <= 0 or size > expected_max:
            local_path.unlink(missing_ok=True)
            return None
        if reported_size is not None and size != reported_size:
            local_path.unlink(missing_ok=True)
            return None
        local_path.chmod(0o600)
        return {"bytes": size, "sha256": checksum(local_path)}
    except (OSError, subprocess.TimeoutExpired):
        if local_path.exists():
            local_path.unlink(missing_ok=True)
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    report = {
        "schema": 1, "mode": "signed_out_selective_oslog_export",
        "created_utc": now(), "status": "not_started",
        "boot_attempted": False, "recovery_verified": False,
        "tablet_partition_writes": False, "credentials_used": False,
        "raw_tracev3_uploaded_to_github": False, "photos": {},
        "inventory": {}, "copies": [], "skipped": [],
    }
    adb = base.adb()
    host = None
    private_dir = None

    def stage(x):
        report["status"] = x
        print("X910 OSLog export:", x, flush=True)

    try:
        report["preflight"] = permitted_boot(adb)
        if not report["preflight"]["ok"]:
            stage("ABORT_preflight")
            return
        # Choose a private directory before device contact; fail closed on
        # symlinks and reuse. Diagnostic log contents remain exclusively here.
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        PRIVATE_BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
        if PRIVATE_BASE.is_symlink():
            stage("ABORT_symlink_base")
            return
        private_dir = PRIVATE_BASE / ("observe-" + stamp)
        private_dir.mkdir(mode=0o700)
        report["mac_private_dir"] = str(private_dir)
        stage("verified_use28")
        p = base.run([adb, "reboot"], timeout=25)
        if p is None or p.returncode:
            stage("ABORT_reboot")
            return
        report["boot_attempted"] = True
        stage("approved_boot_requested")
        for _ in range(22):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=20)
            if ok:
                host = ip
                break
        if host is None:
            stage("NO_authenticated_helper")
            return
        meta, _ = stack.query("waitready 90", host, timeout=114)
        report["ui_ready_command_ok"] = meta["ok"]
        valid = False
        for _ in range(12):
            valid = clock_is_valid(host)
            if valid:
                break
            time.sleep(10)
        report["clock_valid_before_collect"] = valid
        if not valid:
            stage("ABORT_clock_not_synced")
            return

        # Public signed-out storefront: trigger fresh AMS requests; no login.
        stage("observing_signed_out_apps")
        base.remote_call("homebutton", host=host)
        # LaunchServices open-app can leave Home/lock screen visible on X910.
        # FrontBoard was visually validated in native storefront baseline.
        store_ok, _, _ = base.remote_call(
            "open-fbs com.apple.AppStore", host=host, timeout=35)
        report["storefront_open_frontboard_command_ok"] = store_ok
        time.sleep(25)
        base.photo("appstore-after-requests", report)
        base.remote_call("homebutton", host=host)
        music_ok, _, _ = base.remote_call(
            "open-fbs com.apple.Music", host=host, timeout=35)
        report["music_open_frontboard_command_ok"] = music_ok
        time.sleep(32)
        base.photo("music-after-requests", report)
        # Files already persisted in iPadOS Data; never write to Data.
        stage("inventorying_persisted_logs")
        selections = []
        for kind, path in TRACE_DIRS:
            listing = list_recent(host, path, ".tracev3")
            report["inventory"][kind] = listing
            # The helper sorts at most 20 by modification time (newest first).
            # Limit to recent clock-synced files; reject 1970 mtime and old data.
            for item in listing["entries"]:
                age = time.time() - item["mtime_utc_s"]
                if -120 <= age <= 30 * 60 and 0 < item["bytes"] <= MAX_FILE:
                    selections.append((kind, path, item))
        # Prefer Persist, then Special, then Signpost, each internally newest.
        total = 0
        for kind, parent, item in selections:
            if len(report["copies"]) >= MAX_TRACE_FILES:
                break
            if total + item["bytes"] > MAX_TOTAL:
                report["skipped"].append({"kind": kind, "reason": "total_cap"})
                continue
            name = item["name"]
            target = private_dir / kind / name
            copied = fetch_file(host, parent + "/" + name, target,
                                MAX_FILE, item["bytes"])
            if copied is None:
                report["skipped"].append({"kind": kind, "reason": "copy_failed"})
                continue
            total += copied["bytes"]
            report["copies"].append({
                "kind": kind, "name": name,
                "mtime_utc_s": item["mtime_utc_s"], **copied})
        report["total_copied_bytes"] = total
        report["timesync_inventory"] = list_recent(host, TIMESYNC_DIR, "")
        for item in report["timesync_inventory"]["entries"][:MAX_TIMESYNC_FILES]:
            if 0 < item["bytes"] <= 2 * 1024 * 1024:
                copied = fetch_file(host, TIMESYNC_DIR + "/" + item["name"],
                                    private_dir / "timesync" / item["name"],
                                    2 * 1024 * 1024, item["bytes"])
                if copied:
                    report.setdefault("timesync_copies", []).append({
                        "name": item["name"], **copied})
        ver = fetch_file(host, VERSION_FILE, private_dir / "version.plist", 100000)
        report["version_plist_copied"] = bool(ver)
        stage("selective_copy_complete")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if report["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                report["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=26)
                    report["reboot_command_returned"] = ok
                    if not ok:
                        report["rescue_listener"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        if private_dir and private_dir.exists():
            try:
                (private_dir / "inventory.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n")
                (private_dir / "inventory.json").chmod(0o600)
            except OSError:
                pass
        (args.out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("X910 OSLog export: TWRP verified",
              bool(report["recovery_verified"]), flush=True)


if __name__ == "__main__":
    main()
