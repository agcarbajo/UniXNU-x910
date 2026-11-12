#!/usr/bin/env python3
"""Parse the latest privately collected X910 OSLog archive on the Mac only.

Uses the verified local Mandiant UnifiedLogs build patched for X910's
625/12 timebase. Neither tablet nor network is contacted. Raw JSONL, trace
files and diagnostics stay in the Mac's 0700 private folder.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HOME = Path.home()
PRIVATE_BASE = HOME / "x910-work/ipados/ams-oslog-archives"
PARSER_BASE = (HOME / "x910-build/27/x910-payload/rounds"
               / "order003-helper-build-20261111/parser-003d")
EXPECTED_PARSER_SHA256 = "43973acc89929d72b6821fcc40085f182fa160decc79ad56dfa4e92b576e88eb"
INTERESTING = {"Music", "AppStore", "amsaccountsd", "appstored",
               "itunesstored", "akd", "fairplayd.A2"}
MAX_JSONL_SIZE = 2 * 1024 * 1024 * 1024


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for part in iter(lambda: file.read(1048576), b""):
            h.update(part)
    return h.hexdigest()


def best_inventory():
    if not PRIVATE_BASE.is_dir():
        return None
    for path in sorted(PRIVATE_BASE.glob("observe-*/inventory.json"), reverse=True):
        if path.is_symlink():
            continue
        try:
            obj = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if obj.get("copies"):
            return path.parent, obj
    return None


def corrected_parser():
    if not PARSER_BASE.is_dir():
        return None
    candidates = list(PARSER_BASE.rglob("unifiedlog_iterator"))
    for path in candidates[:32]:
        if (path.is_file() and not path.is_symlink() and
            os.access(str(path), os.X_OK) and digest(path) == EXPECTED_PARSER_SHA256):
            return path
    return None


def make_archive(directory, manifest):
    archive = directory / "analysis-current.logarchive"
    archive.mkdir(mode=0o700, exist_ok=True)
    included = []
    for row in manifest["copies"]:
        name, kind = row.get("name"), row.get("kind")
        if kind not in {"Persist", "Special", "Signpost"}:
            continue
        if not isinstance(name, str) or not name.endswith(".tracev3"):
            continue
        if "/" in name or ".." in name or len(name) > 128:
            continue
        original = directory / kind / name
        if not original.is_file() or original.is_symlink():
            continue
        if original.stat().st_size != row.get("bytes") or digest(original) != row.get("sha256"):
            continue
        destination = archive / kind
        destination.mkdir(exist_ok=True, mode=0o700)
        target = destination / name
        if not target.exists():
            os.link(original, target)
        included.append({"kind": kind, "name": name})
    tdir = directory / "timesync"
    if tdir.is_dir():
        for orig in tdir.iterdir():
            if not orig.is_file() or orig.is_symlink():
                continue
            if "/" in orig.name or ".." in orig.name or len(orig.name) > 128:
                continue
            target_dir = archive / "timesync"
            target_dir.mkdir(exist_ok=True, mode=0o700)
            target = target_dir / orig.name
            if not target.exists():
                os.link(orig, target)
    version = directory / "version.plist"
    if version.is_file() and not version.is_symlink():
        dest = archive / "version.plist"
        if not dest.exists():
            os.link(version, dest)
    return archive, included


def summary_of_jsonl(path):
    counts = Counter()
    matched = Counter()
    keys = None
    first_ts, last_ts = None, None
    with path.open("r", errors="replace") as stream:
        for raw in stream:
            counts["lines_total"] += 1
            try:
                row = json.loads(raw)
            except ValueError:
                counts["invalid_json"] += 1
                continue
            if not isinstance(row, dict):
                continue
            counts["json_objects"] += 1
            if keys is None:
                keys = sorted(str(k) for k in row.keys())[:60]
            name = ""
            for key in ("process", "process_name", "processName", "image", "executable"):
                value = row.get(key)
                if isinstance(value, str):
                    name = value.rsplit("/", 1)[-1]
                    if name:
                        break
            if name in INTERESTING:
                matched[name] += 1
            ts = row.get("timestamp", row.get("time", row.get("datetime")))
            if isinstance(ts, str) and len(ts) >= 10:
                stamp = ts[:32]
                if ts.startswith("1970-"):
                    counts["epoch_1970"] += 1
                elif ts.startswith("2026-11-12"):
                    counts["date_2026_11_12"] += 1
                if first_ts is None or stamp < first_ts:
                    first_ts = stamp
                if last_ts is None or stamp > last_ts:
                    last_ts = stamp
    return {
        "counts": dict(counts),
        "interesting_process_counts": dict(matched),
        "json_keys_sample": keys or [],
        "first_timestamp_string": first_ts,
        "last_timestamp_string": last_ts,
        "no_raw_messages_exported": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"schema": 1, "mode": "offline_oslog_corrected_625_12",
              "utc": datetime.now(timezone.utc).isoformat(),
              "tablet_contacted": False, "status": "starting"}
    try:
        found = best_inventory()
        if not found:
            report["status"] = "NO_LOCAL_LOGS"
            return
        directory, inventory = found
        report["source_folder"] = str(directory)
        report["files_reported"] = len(inventory["copies"])
        parser = corrected_parser()
        report["corrected_parser_available"] = bool(parser)
        if parser is None:
            report["status"] = "NO_VALIDATED_PARSER"
            return
        if shutil.disk_usage(str(directory)).free < 8 * 1000**3:
            report["status"] = "NOT_ENOUGH_DISK"
            return
        archive, files = make_archive(directory, inventory)
        report["files_verified"] = files
        report["timesync_files"] = len(list((archive / "timesync").glob("*"))) if (archive / "timesync").exists() else 0
        if not files or not report["timesync_files"]:
            report["status"] = "MISSING_TRACES_OR_TIMESYNC"
            return
        outpath = directory / "parsed-events-private.jsonl"
        errpath = directory / "parser-stderr-private.txt"
        outpath.touch(mode=0o600, exist_ok=True)
        errpath.touch(mode=0o600, exist_ok=True)
        with outpath.open("wb") as stdout, errpath.open("wb") as stderr:
            p = subprocess.run(
                [str(parser), "--mode", "log-archive",
                 "--input", str(archive), "--format", "jsonl"],
                stdout=stdout, stderr=stderr, check=False,
                timeout=180)
        report["parser_exit"] = p.returncode
        report["jsonl_bytes"] = outpath.stat().st_size
        if report["jsonl_bytes"] > MAX_JSONL_SIZE:
            report["status"] = "TOO_MUCH_OUTPUT_PRIVATE"
            return
        # Stream the decoded output line-by-line. The 2026-11-12 X910
        # archive produces ~948 MB of JSONL from ~27 MB of tracev3; no
        # in-memory accumulation and no raw rows sent to GitHub.
        report["event_summary"] = summary_of_jsonl(outpath)
        report["status"] = "PARSED" if p.returncode == 0 else "PARSED_WITH_EXIT_ERROR"
    except subprocess.TimeoutExpired:
        report["status"] = "PARSER_TIMEOUT"
    except Exception as exc:
        report["status"] = "ERROR_" + type(exc).__name__
    finally:
        (args.out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("OSLog offline:", report["status"], flush=True)


if __name__ == "__main__":
    main()
