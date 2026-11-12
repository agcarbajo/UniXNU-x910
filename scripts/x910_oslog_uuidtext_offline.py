#!/usr/bin/env python3
"""Idempotent offline UUIDText coverage and Apple OSLog decoding on local Mac.

Designed for a 15-minute GitHub Actions schedule. NEVER contacts the tablet
or Apple services; raw logs and UUID files stay in a private Mac directory.
Only new/verifiable metadata triggers a parser run; otherwise exits quickly.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import x910_oslog_offline as offline

MAX_FILE_BYTES = 225 * 1024 * 1024
MAX_FILES = 100


def fingerprint(inventory):
    parts = []
    for f in inventory.get("copies", []):
        path = f.get("folder"), f.get("file"), f.get("sha256")
        if all(isinstance(x, str) for x in path):
            parts.append("/".join(path))
    return hashlib.sha256("\n".join(sorted(parts)).encode()).hexdigest()


def verify_metadata(directory):
    """Verify both original and specific missing-strings inventories by SHA.

    DSC cache UUIDs have 32-hex filenames; UUIDText per-binary files have
    the first two hex chars as directory and remaining 30 as filename.
    No symlinks; no uncontrolled path selections from user content.
    """
    import re
    files = []
    seen = set()
    for inventory_name in ("uuidtext-inventory.json", "string-deps-inventory.json", "dsc-inventory.json", "reused-uuidtext-inventory.json"):
        inventory_path = directory / inventory_name
        if not inventory_path.is_file() or inventory_path.is_symlink():
            continue
        try:
            inv = json.loads(inventory_path.read_text())
        except (OSError, ValueError):
            continue
        for row in inv.get("copies", [])[:MAX_FILES]:
            parent, name, expected = row.get("folder"), row.get("file"), row.get("sha256")
            if not (isinstance(parent, str) and isinstance(name, str) and
                    isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected)):
                continue
            if parent == "dsc":
                valid = bool(re.fullmatch(r"[0-9A-F]{32}", name))
                maximum = MAX_FILE_BYTES
            else:
                valid = bool(re.fullmatch(r"[0-9A-F]{2}", parent) and
                             re.fullmatch(r"[0-9A-F]{30}", name))
                maximum = 12 * 1024 * 1024
            if not valid or (parent,name) in seen:
                continue
            folder = directory / "uuidtext" / parent
            candidate = folder / name
            if (folder.is_symlink() or not candidate.is_file() or
                candidate.is_symlink() or candidate.stat().st_size > maximum):
                continue
            if isinstance(row.get("bytes"), int) and candidate.stat().st_size != row["bytes"]:
                continue
            if offline.digest(candidate) != expected:
                continue
            seen.add((parent,name))
            files.append((parent,name,candidate))
    return files, fingerprint({"copies": [
        {"folder": parent, "file": name, "sha256": offline.digest(p)}
        for parent, name, p in files
    ]})


def approved_archive(directory):
    """Both archives must originate from the same fixed, approved use28 probe."""
    if directory.is_symlink():
        return False
    report_file = directory / "inventory.json"
    if not report_file.is_file() or report_file.is_symlink():
        return False
    try:
        data = json.loads(report_file.read_text())
    except (ValueError, OSError):
        return False
    gate = data.get("preflight")
    return (
        isinstance(gate, dict)
        and gate.get("ok") is True
        and gate.get("approved") is True
        and gate.get("local_hashes_match") is True
        and gate.get("esp_hashes_match") is True
        and data.get("status") == "selective_copy_complete"
        and data.get("recovery_verified") is True
        and data.get("boot_attempted") is True
    )


def reuse_verified_metadata(directory):
    """Hardlink UUIDText and DSC from the most recent validated use28 corpus.

    No network, device, account material, or Apple code modification. Exact
    filenames and SHA256 are checked against the source inventory, not taken
    from issue text or a guessed library UUID. 189MB DSC is hardlinked on the
    same Mac filesystem, never recopied or uploaded to GitHub.
    """
    if not approved_archive(directory):
        return 0
    root = directory / "uuidtext"
    if root.is_symlink():
        return 0
    root.mkdir(mode=0o700, exist_ok=True)
    if (directory / "reused-uuidtext-inventory.json").exists():
        return 0
    for source in sorted(directory.parent.glob("observe-*"), reverse=True):
        if source == directory or not approved_archive(source):
            continue
        files, _ = verify_metadata(source)
        if not files:
            continue
        copies = []
        for prefix, name, original in files[:MAX_FILES]:
            sub = root / prefix
            if sub.is_symlink() or original.is_symlink():
                raise RuntimeError("Refusing symlinked UUIDText prefix")
            sub.mkdir(mode=0o700, exist_ok=True)
            destination = sub / name
            if destination.is_symlink():
                raise RuntimeError("Refusing symlinked reused UUIDText")
            if destination.exists():
                if (not destination.is_file() or
                    destination.stat().st_size != original.stat().st_size or
                    offline.digest(destination) != offline.digest(original)):
                    raise RuntimeError("Previously staged metadata mismatch")
            else:
                os.link(original, destination)
            copies.append({
                "folder": prefix, "file": name,
                "bytes": original.stat().st_size,
                "sha256": offline.digest(destination),
            })
        if not copies:
            continue
        manifest = directory / "reused-uuidtext-inventory.json"
        pending = directory / ".reused-uuidtext-inventory.pending"
        if pending.exists() or pending.is_symlink() or manifest.is_symlink():
            raise RuntimeError("Untrusted metadata manifest path")
        try:
            with pending.open("x") as file:
                os.chmod(pending, 0o600)
                json.dump({"schema": 1, "copies": copies}, file, indent=2)
                file.write("\n")
            pending.replace(manifest)
        finally:
            pending.unlink(missing_ok=True)
        return len(copies)
    return 0


def safe_link_metadata(archive, files):
    root = archive / "uuidtext"
    if root.is_symlink():
        raise RuntimeError("Refusing symlinked uuidtext directory")
    root.mkdir(exist_ok=True, mode=0o700)
    included = 0
    for parent, name, file in files:
        sub = root / parent
        if sub.is_symlink():
            raise RuntimeError("Refusing symlinked UUIDText prefix")
        sub.mkdir(exist_ok=True, mode=0o700)
        dst = sub / name
        if dst.is_symlink():
            raise RuntimeError("Refusing symlinked UUIDText file")
        if not dst.exists():
            os.link(file, dst)
        elif dst.stat().st_size != file.stat().st_size or offline.digest(dst) != offline.digest(file):
            raise RuntimeError("Existing metadata changed; cannot overwrite silently")
        included += 1
    return included


def process(out):
    report = {"schema": 1, "status": "starting", "changed": False,
              "created_utc": datetime.now(timezone.utc).isoformat(),
              "tablet_contacted": False, "raw_logs_uploaded": False}
    item = offline.best_inventory()
    if not item:
        report["status"] = "WAITING_TRACE_ARCHIVE"
        return report
    directory, manifest = item
    report["source_path"] = str(directory)
    files, sig = verify_metadata(directory)
    if not files:
        report["reused_verified_metadata_files"] = reuse_verified_metadata(directory)
        files, sig = verify_metadata(directory)
    report["verified_uuidtext_files"] = sum(1 for prefix, _, _ in files if prefix != "dsc")
    report["verified_dsc_files"] = sum(1 for prefix, _, _ in files if prefix == "dsc")
    if not files:
        report["status"] = "WAITING_UUIDTEXT"
        return report
    previous = directory / "uuidtext-decoded-progress.json"
    if previous.exists() and not previous.is_symlink():
        try:
            old = json.loads(previous.read_text())
            if (old.get("fingerprint") == sig and
                old.get("status") == "DECODE_COMPLETE"):
                report.update({
                    "status": "ALREADY_DECODED",
                    "interesting_process_counts": old.get("interesting_process_counts", {}),
                    "events_dated_today": old.get("events_dated_today", 0),
                })
                return report
        except (ValueError, OSError):
            pass
    parser = offline.corrected_parser()
    if parser is None:
        report["status"] = "NO_APPROVED_PARSER"
        return report
    if shutil.disk_usage(str(directory)).free < 8_000_000_000:
        report["status"] = "LOW_DISK"
        return report
    archive, included = offline.make_archive(directory, manifest)
    report["trace_files"] = len(included)
    report["uuidtext_linked"] = safe_link_metadata(archive, files)
    if not included:
        report["status"] = "NO_VERIFIED_TRACES"
        return report
    private = directory / "parsed-events-uuidtext-private.jsonl"
    errors = directory / "uuidtext-reparse-stderr-private.txt"
    with private.open("wb") as stdout, errors.open("wb") as stderr:
        p = subprocess.run([str(parser), "--mode", "log-archive",
                            "--input", str(archive), "--format", "jsonl"],
                           stdout=stdout, stderr=stderr, check=False,
                           timeout=240)
    report["parser_exit"] = p.returncode
    report["jsonl_bytes"] = private.stat().st_size
    if report["jsonl_bytes"] > offline.MAX_JSONL_SIZE:
        report["status"] = "TOO_MUCH_OUTPUT"
        return report
    summary = offline.summary_of_jsonl(private)
    report["interesting_process_counts"] = summary["interesting_process_counts"]
    report["events_dated_today"] = summary["counts"].get("date_2026_11_12", 0)
    report["status"] = "DECODE_COMPLETE" if p.returncode == 0 else "DECODE_EXIT_ERROR"
    report["changed"] = report["status"] == "DECODE_COMPLETE"
    if report["changed"]:
        progress = {
            "fingerprint": sig, "status": report["status"],
            "interesting_process_counts": report["interesting_process_counts"],
            "events_dated_today": report["events_dated_today"],
        }
        previous.write_text(json.dumps(progress, indent=2) + "\n")
        previous.chmod(0o600)
    return report



def persist_transition(data, location=None):
    """Publish only new meaningful states; avoid 96 identical comments/day."""
    where = location or offline.PRIVATE_BASE
    if where.is_symlink():
        return False
    where.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = where / ".uuidtext-quarterhour-last-status.json"
    if path.is_symlink():
        return False
    status = data.get("status")
    normalized = "DECODE_COMPLETE" if status in ("DECODE_COMPLETE", "ALREADY_DECODED") else status
    # Each verified OSLog archive has its own events, even when the number
    # of UUIDText files, DSC files and resolved process names is unchanged.
    # Without the source identity a *new successful decode* is suppressed
    # and the AMS triage step never runs (observed in run #43287472707).
    import re
    archive = Path(str(data.get("source_path", ""))).name
    archive_id = archive if re.fullmatch(
        r"observe-[0-9]{8}T[0-9]{6}Z", archive) else ""
    state = {
        "status": normalized,
        "source_archive": archive_id,
        "verified_uuidtext_files": data.get("verified_uuidtext_files", 0),
        "verified_dsc_files": data.get("verified_dsc_files", 0),
        "interesting_process_counts": data.get("interesting_process_counts", {}),
    }
    if path.is_file():
        try:
            if json.loads(path.read_text()) == state:
                return False
        except (OSError, ValueError):
            pass
    path.write_text(json.dumps(state, sort_keys=True) + "\n")
    path.chmod(0o600)
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    try:
        data = process(a.out)
    except subprocess.TimeoutExpired:
        data = {"status": "PARSER_TIMEOUT", "changed": False,
                "tablet_contacted": False}
    except Exception as error:
        data = {"status": "ERROR_" + type(error).__name__,
                "changed": False, "tablet_contacted": False}
    # Notify only when the verified offline state actually changes.
    try:
        data["changed"] = persist_transition(data)
    except OSError:
        data["changed"] = False
    # Stable, non-secret numeric summary. Prevent noisy quarterly comments.
    (a.out / "report.json").write_text(json.dumps(data, indent=2) + "\n")
    print("X910 UUIDText quarter-hour offline:", data["status"], flush=True)


if __name__ == "__main__":
    main()
