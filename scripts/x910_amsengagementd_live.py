#!/usr/bin/env python3
"""Check original amsengagementd executable/launchd registration on live use28.

Only reads launchd plists, directory listings, and process presence using the
existing authenticated X910 helper. Does not alter the system or bypass
FairPlay. Boots approved unchanged use28 and returns to TWRP.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import plistlib
import re
import subprocess
import time

import x910_services_live as base
import x910_services_stack as stack
from x910_ams_observe import permitted_boot, try_rescue, clock_is_valid
from x910_amsengagementd_audit import inspect_plist

FRAMEWORK = "/System/Library/PrivateFrameworks/AppleMediaServicesUI.framework"
DIRS = (
    "/System/Library/LaunchAgents",
    "/System/Library/LaunchDaemons",
    FRAMEWORK,
)
PLISTS = (
    "/System/Library/LaunchAgents/com.apple.amsengagementd.plist",
    "/System/Library/LaunchAgents/com.apple.xpc.amsengagementd.plist",
    "/System/Library/LaunchDaemons/com.apple.amsengagementd.plist",
    "/System/Library/LaunchDaemons/com.apple.xpc.amsengagementd.plist",
)
PROCESS_NAMES = ("amsengagementd", "fairplayd.A2", "amsaccountsd", "appstored", "itunesstored")


def discover_matching_entries(text, substring="amsengagement"):
    """Report only matching entries, never entire private directory listings."""
    if not isinstance(text, str):
        return []
    entries = []
    for line in text.splitlines():
        if substring.lower() not in line.lower():
            continue
        match = re.match(r"^\s*([d-])\s+(\d+)\s+([A-Za-z0-9._-]{3,130})\s*$", line)
        if match:
            entries.append({"is_directory": match.group(1) == "d",
                            "size_bytes": int(match.group(2)),
                            "filename": match.group(3)})
    return entries[:12]


def parse_launchd_disabled(raw):
    """Interpret only the exact known launchd job label; no raw disabled.plist."""
    if not isinstance(raw, str):
        return "unavailable"
    matches = re.findall(
        r"\bcom\.apple\.amsengagementd=(YES|NO|true|false|1|0)\b",
        raw, flags=re.I)
    if len(matches) == 1:
        return ("disabled" if matches[0].lower() in ("yes", "true", "1")
                else "explicitly_enabled")
    if re.search(r"\bjobs\s+amsengagementd:\s+\d+\s+entries,\s+0\s+match:",raw):
        return "not_in_disabled_list"
    return "unverified"


def remote_plist(host, remote_path, out_folder):
    """Bounded download of only known Apple launchd plists into Mac temp."""
    base_name = remote_path.rsplit("/", 1)[-1]
    if remote_path not in PLISTS:
        return {"downloaded": False}
    local = out_folder / ("temp-" + str(PLISTS.index(remote_path)) + ".plist")
    try:
        p = subprocess.run(
            ["/usr/bin/python3", str(base.REMOTE),
             "--host", host, "--out", str(local), "cat " + remote_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=35, check=False)
        if p.returncode != 0 or not local.is_file():
            return {"downloaded": False}
        size = local.stat().st_size
        if size == 0 or size > 2 * 1024 * 1024:
            return {"downloaded": False, "invalid_size": True}
        return {"downloaded": True, "size_bytes": size,
                "launchd": inspect_plist(local)}
    except (subprocess.TimeoutExpired, OSError):
        return {"downloaded": False, "error": "transport_failure"}
    finally:
        local.unlink(missing_ok=True)


def process_query(host):
    report = {}
    for proc in PROCESS_NAMES:
        ok, _, raw = base.remote_call("alive " + proc, host=host, timeout=22)
        # Existing helper outputs one status line. Never export PID/raw logs.
        lines = [ln.lower() for ln in (raw or "").splitlines()
                 if "alive " + proc.lower() in ln.lower()]
        report[proc] = {
            "transport_ok": ok,
            "response_lines": len(lines),
            "explicitly_absent": any("none" in ln or " 0 " in ln for ln in lines),
        }
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    out = {
        "schema": 1, "status": "starting",
        "utc": datetime.now(timezone.utc).isoformat(),
        "mode": "live_original_amsengagementd",
        "boot_attempted": False, "tablet_partitions_written": False,
        "apple_credentials_used": False,
        "recovery_verified": False, "directories": {}, "plists": {},
        "snapshots": {}, "photos": {},
    }
    host = None
    adb = base.adb()
    def stage(status):
        out["status"] = status
        print("amsengagementd live audit:", status, flush=True)
    try:
        out["preflight"] = permitted_boot(adb)
        if not out["preflight"].get("ok"):
            stage("ABORT_preflight")
            return
        stage("approved_use28_ESP_verified")
        p = base.run([adb, "reboot"], timeout=20)
        if p is None or p.returncode:
            stage("ABORT_reboot")
            return
        out["boot_attempted"] = True
        for _ in range(23):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=24)
            if ok:
                host = ip
                break
        if host is None:
            stage("NO_authenticated_helper")
            return
        base.remote_call("waitready 90", host=host, timeout=112)
        for _ in range(11):
            if clock_is_valid(host):
                break
            time.sleep(10)
        stage("read_only_live_file_audit")
        ok, _, text = base.remote_call("jobs amsengagementd", host=host, timeout=25)
        out["amsengagementd_launchd_disabled"] = {
            "query_ok": ok,
            "state": parse_launchd_disabled(text),
        }
        for directory in DIRS:
            ok, _, text = base.remote_call("ls " + directory, host=host, timeout=60)
            out["directories"][directory] = {
                "query_ok": ok,
                "amsengagement_entries": discover_matching_entries(text),
            }
        # No binary fetch, root mount, or changes to launchd.
        for path in PLISTS:
            out["plists"][path] = remote_plist(host, path, args.out)
        out["snapshots"]["before_apps"] = process_query(host)
        # open-app only invokes LaunchServices and did not bring either app
        # onscreen in run #43282956277 (lock screen / Home photos).
        # Use the previously validated FrontBoard launch path.
        base.remote_call("homebutton", host=host, timeout=22)
        opened_store, _, _ = base.remote_call(
            "open-fbs com.apple.AppStore", host=host, timeout=35)
        out["open_appstore_frontboard"] = opened_store
        time.sleep(30)
        base.photo("store-ams-check", out)
        out["snapshots"]["after_appstore"] = process_query(host)
        base.remote_call("homebutton", host=host, timeout=22)
        opened_music, _, _ = base.remote_call(
            "open-fbs com.apple.Music", host=host, timeout=35)
        out["open_music_frontboard"] = opened_music
        time.sleep(34)
        base.photo("music-ams-check", out)
        out["snapshots"]["after_music"] = process_query(host)
        stage("LIVE_AUDIT_COMPLETE")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if out["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                out["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=28)
                    out["reboot_requested"] = ok
                    if not ok:
                        out["rescue_attempt"] = try_rescue(host)
                out["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        (args.out / "report.json").write_text(
            json.dumps(out, indent=2, ensure_ascii=False) + "\n")
        print("amsengagementd: recovery returned", out["recovery_verified"], flush=True)


if __name__ == "__main__":
    main()
