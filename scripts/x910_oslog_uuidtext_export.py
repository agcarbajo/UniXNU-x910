#!/usr/bin/env python3
"""Copy bounded Apple unified-log UUIDText metadata for an approved X910 boot.

The files are taken from /private/var/db/uuidtext using the existing
authenticated helper's read-only lsdir / cat operations. Never writes
partitions or changes Apple services. Raw UUIDText remains in a private
Mac directory; GitHub gets only hashes and counts.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import time
from datetime import datetime, timezone

import x910_services_live as base
import x910_oslog_uuid_priority as priority
import x910_oslog_offline as offline
import x910_oslog_selective_export as exported
from x910_ams_observe import permitted_boot, clock_is_valid, try_rescue


MAX_FILES = 40
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
ROOT = "/private/var/db/uuidtext"


def targets(priority_report):
    """Choose exact UUIDText files, not unrestricted directory collection."""
    result = []
    seen = set()
    for group, limit in (("process_uuid_priority", 22),
                         ("library_uuid_priority", 18)):
        for row in priority_report.get(group, [])[:limit]:
            value = priority.uuid_clean(row.get("uuid"))
            if not value:
                continue
            candidates = [("uuidtext", value[:2], value[2:])]
            # DSC files have the complete cache UUID as their filename.
            if group == "library_uuid_priority":
                candidates.append(("dsc", "dsc", value))
            for mode, folder, name in candidates:
                key = (folder, name)
                if key not in seen:
                    seen.add(key)
                    result.append((mode, folder, name))
    return result[:MAX_FILES]


def report_metadata(host, directory, filename):
    """Verify actual file name and size via helper lsdir before any transfer."""
    listing = exported.list_recent(host, directory, filename)
    for row in listing.get("entries", []):
        if row["name"] == filename and 0 < row["bytes"] <= MAX_FILE_BYTES:
            return row["bytes"]
    return None


def selected_uuidtext_source():
    found = offline.best_inventory()
    if not found:
        return None
    directory, manifest = found
    source = directory / "parsed-events-private.jsonl"
    if not source.is_file() or source.is_symlink():
        return None
    return directory, source, manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    report = {
        "schema": 1, "mode": "uuidtext_bounded_export",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "boot_attempted": False, "recovery_verified": False,
        "tablet_partitions_written": False, "apple_credentials_used": False,
        "copies": [], "missing": [], "status": "not_started",
    }
    adb = base.adb()
    host = None

    def stage(value):
        report["status"] = value
        print("UUIDText export:", value, flush=True)

    try:
        source = selected_uuidtext_source()
        if source is None:
            stage("ABORT_no_current_private_trace")
            return
        directory, jsonl, manifest = source
        report["source_directory"] = str(directory)
        report["preflight"] = permitted_boot(adb)
        if not report["preflight"]["ok"]:
            stage("ABORT_preflight")
            return
        if shutil.disk_usage(str(directory)).free < 8_000_000_000:
            stage("ABORT_low_disk")
            return
        selection = targets(priority.scan(jsonl, manifest))
        report["candidate_count"] = len(selection)
        if not selection:
            stage("ABORT_no_priority_uuids")
            return
        root = directory / "uuidtext"
        if root.is_symlink():
            stage("ABORT_symlink_metadata_folder")
            return
        root.mkdir(exist_ok=True, mode=0o700)
        stage("use28_hashes_verified")
        started = base.run([adb, "reboot"], timeout=25)
        if started is None or started.returncode:
            stage("ABORT_reboot_failed")
            return
        report["boot_attempted"] = True
        stage("boot_requested")
        for _ in range(22):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=22)
            if ok:
                host = ip
                break
        if host is None:
            stage("NO_authenticated_helper")
            return
        base.remote_call("waitready 90", host=host, timeout=112)
        for _ in range(12):
            if clock_is_valid(host):
                break
            time.sleep(10)
        # UUIDText files do not require an Apple Account or time sync to read.
        stage("reading_existing_uuidtext")
        total = 0
        for mode, folder, name in selection:
            remote_dir = ROOT + "/" + folder
            # Avoid exposing arbitrary filesystem paths or unbounded reads.
            if (not re.fullmatch(r"(?:[0-9A-F]{2}|dsc)", folder) or
                not re.fullmatch(r"[0-9A-F]{30,32}", name)):
                continue
            expected = report_metadata(host, remote_dir, name)
            if expected is None:
                report["missing"].append({"kind": mode, "reason": "not_listed_or_unreadable"})
                continue
            if total + expected > MAX_TOTAL_BYTES:
                stage("limit_reached")
                break
            destination = root / folder / name
            if destination.exists() and not destination.is_symlink():
                if (destination.is_file() and destination.stat().st_size == expected):
                    report["copies"].append({
                        "kind": mode, "folder": folder, "file": name,
                        "bytes": expected, "sha256": exported.checksum(destination),
                        "reused": True,
                    })
                    continue
                stage("ABORT_existing_path_mismatch")
                break
            copied = exported.fetch_file(
                host, remote_dir + "/" + name, destination,
                MAX_FILE_BYTES, reported_size=expected)
            if copied:
                total += copied["bytes"]
                report["copies"].append({
                    "kind": mode, "folder": folder, "file": name, **copied})
            else:
                report["missing"].append({"kind": mode, "reason": "read_failed"})
        report["bytes_copied"] = total
        stage("uuidtext_selected_copy_finished")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if report["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                report["recovery_verified"] = True
            else:
                if host is not None:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=27)
                    report["reboot_requested"] = ok
                    if not ok:
                        report["rescue"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        if source is not None:
            private_report = source[0] / "uuidtext-inventory.json"
            private_report.write_text(json.dumps(report, indent=2) + "\n")
            private_report.chmod(0o600)
        (args.out / "report.json").write_text(
            json.dumps(report, indent=2) + "\n")
        print("UUIDText export: TWRP verified", report["recovery_verified"], flush=True)


if __name__ == "__main__":
    main()
