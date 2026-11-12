#!/usr/bin/env python3
"""Compare native macOS log show on existing approved X910 OSLog archive.

Offline Mac only. All raw output is held temporarily in the runner's private
directory and deleted; only category counts are exported. Never touches the
tablet, Apple accounts, credentials or binaries.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

import x910_oslog_offline as offline

MAX_OUTPUT = 100 * 1024**2
MAX_LINES = 250000
PREDICATE = (
    '(process == "fairplayd.A2" OR process == "appstored" OR '
    'process == "Music" OR process == "AppStore" OR '
    'subsystem CONTAINS[c] "AppleMediaServices" OR '
    'subsystem CONTAINS[c] "StoreKit")'
)
MATCHERS = {
    "fairplay": re.compile(r"fairplayd|FairPlay", re.I),
    "applemediaservices": re.compile(r"AppleMediaServices|AMSBag|amsaccountsd", re.I),
    "appstore": re.compile(r"\bAppStore\b|appstored|StoreKit", re.I),
    "music": re.compile(r"\bMusic\b|musicd", re.I),
    "xpc": re.compile(r"\bxpc\b|mach-lookup", re.I),
    "network": re.compile(r"\bnetwork\b|NSURLSession|CFNetwork|TLS", re.I),
    "error_terms_unverified": re.compile(r"\b(?:error|failed|denied|invalidated)\b", re.I),
}


def summarize_lines(path):
    counts = Counter()
    with path.open("r", errors="replace") as stream:
        for line in stream:
            counts["lines_read"] += 1
            if counts["lines_read"] > MAX_LINES:
                counts["truncated_line_limit"] += 1
                break
            for name, regex in MATCHERS.items():
                if regex.search(line):
                    counts[name] += 1
    return dict(counts)


def native_archive(directory):
    if not directory.is_dir() or directory.is_symlink():
        return None
    path = directory / "analysis-current.logarchive"
    if path.is_symlink() or not path.is_dir():
        return None
    # Archive only; do not accept arbitrary filesystem paths as input.
    if not (path / "Persist").is_dir():
        return None
    return path


def run(args):
    report = {
        "schema": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "NO_APPROVED_ARCHIVE",
        "tablet_contacted": False,
        "partition_writes": False,
        "raw_messages_exported": False,
    }
    found = offline.best_inventory()
    if not found:
        return report
    directory, _ = found
    report["source_archive"] = directory.name
    archive = native_archive(directory)
    if archive is None:
        report["status"] = "NO_REBUILT_ARCHIVE"
        return report
    logfile = Path("/usr/bin/log")
    if not logfile.is_file():
        report["status"] = "NO_NATIVE_LOG_TOOL"
        return report
    stdout = args.out / "native-raw-private.tmp"
    stderr = args.out / "native-stderr-private.tmp"
    try:
        stdout.touch(mode=0o600, exist_ok=True)
        stderr.touch(mode=0o600, exist_ok=True)
        stdout.chmod(0o600)
        stderr.chmod(0o600)
        with stdout.open("wb") as out, stderr.open("wb") as err:
            p = subprocess.run(
                [str(logfile), "show", "--archive", str(archive), "--style", "compact",
                 "--info", "--predicate", PREDICATE],
                stdout=out, stderr=err, check=False, timeout=155)
        report["exit_code"] = p.returncode
        report["stdout_bytes"] = stdout.stat().st_size
        report["stderr_bytes"] = stderr.stat().st_size
        if stdout.stat().st_size > MAX_OUTPUT:
            report["status"] = "OUTPUT_LIMIT"
        elif p.returncode != 0:
            report["status"] = "NATIVE_DECODER_REJECTED_ARCHIVE"
        else:
            report["counts"] = summarize_lines(stdout)
            report["status"] = "COMPLETE"
    except subprocess.TimeoutExpired:
        report["status"] = "NATIVE_DECODER_TIMEOUT"
    except OSError:
        report["status"] = "NATIVE_DECODER_OS_ERROR"
    finally:
        stdout.unlink(missing_ok=True)
        stderr.unlink(missing_ok=True)
    return report


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args=ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.out.chmod(0o700)
    report=run(args)
    (args.out / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print("X910 native log show:", report["status"],
          report.get("counts", {}).get("lines_read", 0), flush=True)


if __name__=="__main__":
    main()
