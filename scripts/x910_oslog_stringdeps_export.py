#!/usr/bin/env python3
"""Bounded read-only capture of exact OSLog UUIDText and real DSC files.

Uses a priority manifest derived from previous Mac-only parser diagnostics,
NOT issue text. The DSC UUID is read from the device's actual dsc directory,
never guessed from library_uuid. Requires approved use28 hashes and TWRP.
Never alters the ESP, iPadOS root/Data partitions, credentials or Apple code.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import time

import x910_services_live as base
import x910_oslog_offline as offline
import x910_oslog_selective_export as exporter
from x910_ams_observe import permitted_boot, clock_is_valid, try_rescue

REMOTE_ROOT = "/private/var/db/uuidtext"
MAX_UUIDTEXT = 12 * 1024**2
MAX_DSC = 128 * 1024**2
MAX_UUID_TOTAL = 48 * 1024**2
MAX_DSC_TOTAL = 160 * 1024**2
MAX_UUID_FILES = 18
MAX_DSC_FILES = 2


def priority_files(manifest):
    """Focused list from true missing-string decoder errors, no arbitrary paths."""
    result = []
    seen = set()
    for key, n in (("apple_subsystem_missing_uuid_top", 8),
                   ("missing_uuid_top", 16)):
        for obj in manifest.get(key, [])[:n]:
            uid = obj.get("uuid")
            if not isinstance(uid, str):
                continue
            uid = uid.replace("-", "").upper()
            if not re.fullmatch(r"[0-9A-F]{32}", uid) or uid in seen:
                continue
            seen.add(uid)
            result.append((uid[:2], uid[2:]))
    return result[:MAX_UUID_FILES]


def remote_bytes(host, remote, dest, expected, max_size):
    """Retrieve a single known file from the authenticated helper; no shell."""
    if expected < 1 or expected > max_size or dest.is_symlink() or dest.exists():
        return None
    dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if dest.parent.is_symlink():
        return None
    import hashlib
    try:
        p = subprocess.run(
            ["/usr/bin/python3", str(base.REMOTE),
             "--host", host, "--out", str(dest), "cat " + remote],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=260, check=False)
        if p.returncode or not dest.is_file() or dest.stat().st_size != expected:
            dest.unlink(missing_ok=True)
            return None
        h = hashlib.sha256()
        with dest.open("rb") as file:
            for chunk in iter(lambda: file.read(2**20), b""):
                h.update(chunk)
        dest.chmod(0o600)
        return {"bytes": expected, "sha256": h.hexdigest()}
    except (subprocess.TimeoutExpired, OSError):
        dest.unlink(missing_ok=True)
        return None


def existing_or_remote(host, folder, name, dest, reported_size, maximum):
    """Reuse exact-sized file (don't overwrite) or copy from known location."""
    if dest.is_symlink():
        return None, "symlink"
    if dest.exists():
        if dest.is_file() and dest.stat().st_size == reported_size:
            return {"bytes": reported_size, "sha256": offline.digest(dest)}, "reused"
        return None, "existing_mismatch"
    result = remote_bytes(
        host, REMOTE_ROOT + "/" + folder + "/" + name, dest,
        reported_size, maximum)
    return result, "copied" if result else "copy_failed"


def select_size(host, directory, name):
    listing = exporter.list_recent(host, directory, name)
    for row in listing.get("entries", []):
        if row.get("name") == name:
            return row.get("bytes")
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    report = {
        "schema": 1, "mode": "missing_uuidtext_and_dsc_export",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "starting", "boot_attempted": False,
        "recovery_verified": False, "tablet_partitions_written": False,
        "apple_credentials_used": False, "copies": [],
        "skips": [], "dsc_inventory": [], "uuid_targets": [],
    }
    adb = base.adb()
    host = None
    folder = None

    def stage(s):
        report["status"] = s
        print("Missing OSLog strings:", s, flush=True)

    try:
        current = offline.best_inventory()
        if not current:
            stage("ABORT_no_source_trace")
            return
        folder, _ = current
        priority = folder / "missing-string-priority.json"
        if priority.is_symlink() or not priority.is_file():
            stage("ABORT_no_specific_UUID_priority")
            return
        data = json.loads(priority.read_text())
        targets = priority_files(data)
        report["uuid_targets"] = len(targets)
        if not targets:
            stage("ABORT_no_target_files")
            return
        report["preflight"] = permitted_boot(adb)
        if not report["preflight"].get("ok"):
            stage("ABORT_use28_ESP_mismatch_or_recovery")
            return
        destination_root = folder / "uuidtext"
        if destination_root.is_symlink():
            stage("ABORT_metadata_symlink")
            return
        destination_root.mkdir(exist_ok=True, mode=0o700)
        stage("use28_hashes_verified")
        boot = base.run([adb, "reboot"], timeout=25)
        if boot is None or boot.returncode:
            stage("ABORT_reboot_failed")
            return
        report["boot_attempted"] = True
        for _ in range(23):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=22)
            if ok:
                host = ip
                break
        if not host:
            stage("NO_authenticated_helper")
            return
        base.remote_call("waitready 90", host=host, timeout=114)
        # No Account/DRM requests. Read only pre-existing log format files.
        stage("reading_requested_UUIDText")
        size_sum = 0
        for prefix, name in targets:
            remote_dir = REMOTE_ROOT + "/" + prefix
            size = select_size(host, remote_dir, name)
            if not isinstance(size, int) or size < 1:
                report["skips"].append({"kind": "uuidtext", "reason": "not_listed"})
                continue
            if size > MAX_UUIDTEXT or size_sum + size > MAX_UUID_TOTAL:
                report["skips"].append({"kind": "uuidtext", "reason": "too_large",
                                        "bytes": size})
                continue
            dest = destination_root / prefix / name
            record, status = existing_or_remote(
                host, prefix, name, dest, size, MAX_UUIDTEXT)
            if record:
                report["copies"].append({
                    "kind": "uuidtext", "folder": prefix, "file": name,
                    **record, "source": status})
                if status == "copied":
                    size_sum += size
            else:
                report["skips"].append({"kind": "uuidtext", "reason": status})
        # Crucial: dsc filenames are *cache* UUIDs. library_uuid is NOT a
        # reliable name for /uuidtext/dsc/<cache UUID>.
        stage("discovering_real_DSC_files")
        listing = exporter.list_recent(host, REMOTE_ROOT + "/dsc", "")
        candidates = [
            row for row in listing.get("entries", [])
            if re.fullmatch(r"[0-9A-Fa-f]{32}", str(row.get("name", "")))
        ]
        report["dsc_inventory"] = [
            {"bytes": row["bytes"], "mtime_utc_s": row["mtime_utc_s"],
             "filename_length": len(row["name"])}
            for row in candidates[:20]]
        dsc_total = 0
        copied_dsc = 0
        for entry in candidates:
            if copied_dsc >= MAX_DSC_FILES:
                break
            name = entry["name"].upper()
            size = entry["bytes"]
            if (size < 1 or size > MAX_DSC or
                    dsc_total + size > MAX_DSC_TOTAL):
                report["skips"].append({"kind": "dsc", "reason": "too_large",
                                        "bytes": size})
                continue
            dest = destination_root / "dsc" / name
            record, status = existing_or_remote(
                host, "dsc", entry["name"], dest, size, MAX_DSC)
            if record:
                report["copies"].append({
                    "kind": "dsc", "folder": "dsc", "file": name,
                    **record, "source": status})
                copied_dsc += 1
                if status == "copied":
                    dsc_total += size
            else:
                report["skips"].append({"kind": "dsc", "reason": status})
        stage("copy_finished")
    except Exception as ex:
        stage("ERROR_" + type(ex).__name__)
    finally:
        if report["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                report["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=28)
                    report["reboot_requested"] = ok
                    if not ok:
                        report["rescue_attempt"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        if folder is not None:
            inventory = folder / "string-deps-inventory.json"
            if not inventory.is_symlink():
                inventory.write_text(json.dumps(report, indent=2) + "\n")
                inventory.chmod(0o600)
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print("String dependencies: recovery", report["recovery_verified"], flush=True)

if __name__ == "__main__":
    main()
