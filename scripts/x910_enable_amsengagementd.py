#!/usr/bin/env python3
"""Only re-enable an original, explicitly disabled Apple amsengagementd job.

Uses the existing authenticated X910 helper. A private SHA256-verified
backup of launchd disabled.plist is mandatory before any mutation.
Re-enabling is effective after next boot. Changes only the original
launchd disabled-label entry, not Apple binaries, credentials or DRM.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import time

import x910_services_live as base
from x910_ams_observe import permitted_boot, try_rescue
from x910_amsengagementd_live import parse_launchd_disabled, remote_plist

LABEL = "com.apple.amsengagementd"
DISABLED_PLIST = "/private/var/db/com.apple.xpc.launchd/disabled.plist"
BACKUP_ROOT = base.HOME / "x910-work/ipados/amsengagementd-backups"
MAX_PLIST_BYTES = 2 * 1024 * 1024


def validate_plist_backup(content):
    if not isinstance(content, bytes) or not 10 < len(content) <= MAX_PLIST_BYTES:
        raise ValueError("Invalid disabled.plist byte size")
    record = plistlib.loads(content)
    if not isinstance(record, dict):
        raise ValueError("Expected launchd disabled dictionary")
    if record.get(LABEL) is not True:
        raise ValueError("amsengagementd is not explicitly disabled")
    return len(record)


def private_backup(host):
    BACKUP_ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    if BACKUP_ROOT.is_symlink():
        raise ValueError("Refusing symlinked backup root")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest_dir = BACKUP_ROOT / ("pre-enable-" + stamp)
    dest_dir.mkdir(mode=0o700)
    destination = dest_dir / "disabled.plist"
    p = subprocess.run(
        ["/usr/bin/python3", str(base.REMOTE), "--host", host,
         "--out", str(destination), "cat " + DISABLED_PLIST],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=35, check=False)
    if p.returncode or not destination.is_file() or destination.is_symlink():
        raise ValueError("Private launchd backup not copied")
    content = destination.read_bytes()
    number = validate_plist_backup(content)
    os.chmod(destination, 0o600)
    return {"file": destination,
            "sha256": hashlib.sha256(content).hexdigest(),
            "count": number}


def job_state(host):
    ok, _, raw = base.remote_call("jobs amsengagementd", host=host, timeout=25)
    return parse_launchd_disabled(raw) if ok else "unavailable"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    result = {
        "schema": 1, "status": "starting", "mode": "enable_original_amsengagementd",
        "utc": datetime.now(timezone.utc).isoformat(),
        "boot_attempted": False, "launchd_entry_modified": False,
        "apple_software_modified": False, "apple_credentials_used": False,
        "recovery_verified": False,
    }
    adb = base.adb()
    host = None

    def stage(status):
        result["status"] = status
        print("X910 amsengagementd:", status, flush=True)

    try:
        result["preflight"] = permitted_boot(adb)
        if not result["preflight"].get("ok"):
            stage("ABORT_preflight")
            return
        rb = base.run([adb, "reboot"], timeout=25)
        if rb is None or rb.returncode:
            stage("ABORT_boot")
            return
        result["boot_attempted"] = True
        for _ in range(23):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=22)
            if ok:
                host = ip
                break
        if host is None:
            stage("ABORT_no_helper")
            return
        base.remote_call("waitready 90", host=host, timeout=110)
        before = job_state(host)
        result["launchd_before"] = before
        if before != "disabled":
            stage("NO_CHANGE_not_explicitly_disabled")
            return
        orig = remote_plist(
            host, "/System/Library/LaunchDaemons/com.apple.amsengagementd.plist",
            args.out)
        result["native_service_present"] = bool(
            orig.get("launchd", {}).get("exact_xpc_service_declared"))
        if not result["native_service_present"]:
            stage("ABORT_native_service_not_verified")
            return
        backup = private_backup(host)
        result["backup_verified"] = True
        result["backup_sha256"] = backup["sha256"]
        result["backup_entry_count"] = backup["count"]
        ok, _, response = base.remote_call(
            "enablejob " + LABEL, host=host, timeout=30)
        result["enable_command_accepted"] = ok
        result["launchd_entry_modified"] = bool(
            ok and response and "removed from" in response)
        after = job_state(host)
        result["launchd_after"] = after
        if after != "not_in_disabled_list":
            # Revert that one flag if postcondition not met.
            rollback, _, _ = base.remote_call(
                "disablejob " + LABEL, host=host, timeout=30)
            result["rollback_requested"] = rollback
            result["rollback_state"] = job_state(host)
            stage("ABORT_postcondition_unconfirmed")
            return
        result["launchd_entry_modified"] = True
        stage("ENABLED_PENDING_NEXT_BOOT")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if result["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                result["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=28)
                    result["reboot_requested"] = ok
                    if not ok:
                        result["rescue_attempt"] = try_rescue(host)
                result["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        (args.out / "report.json").write_text(json.dumps(result, indent=2) + "\n")
        print("amsengagementd recovery", result["recovery_verified"], flush=True)


if __name__ == "__main__":
    main()
