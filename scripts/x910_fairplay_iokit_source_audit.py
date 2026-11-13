#!/usr/bin/env python3
"""Bounded, read-only audit of the X910 Mac's local XNU IOKit source.

This is a SOURCE-PRESENCE audit, not an instrumentation build or proof of a
usable hook. Report only predefined booleans; never source, paths, secrets,
process identifiers or driver/DRM payloads.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time

ROOTS = {
    "x910_work": Path.home() / "x910-work",
    "x910_build": Path.home() / "x910-build/27",
    "x910_projects": Path("/Volumes/DATA/Proyectos/x910/iPad OS"),
    "x910_codex": Path("/Volumes/DATA/Codex/X910-iPadOS27"),
}
TARGETS = {"IOUserClient.cpp", "IOService.cpp"}
SKIP_DIRS = {
    ".git", "node_modules", "DerivedData", "Caches", "logs", "artifacts",
    "ipsw", "volumes", "volumes-backup", "build", "out", "obj", "firmware",
    "sysroot", "SDKs", "actions-runner", "__pycache__", ".venv",
}
MAX_DIRS = 9000
MAX_SECONDS = 22
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_HITS = 8
# Probe the actual UniXNU feed/prepared-tree layouts BEFORE the fallback walk.
# out/build remain excluded from the broad walk: traversing GPU and SDK trees
# is both expensive and irrelevant. These globs have fixed depth.
SOURCE_LAYOUTS = (
    "UniXNU*/out/feeds/xnu-*/iokit/Kernel",
    "UniXNU*/out/*/*/*/tree/.cache/xnu-work/iokit/Kernel",
    "out/feeds/xnu-*/iokit/Kernel",
    "out/*/*/*/tree/.cache/xnu-work/iokit/Kernel",
    "iokit/Kernel",
)
PATTERNS = {
    "open_extended_entry": r"\bis_io_service_open_extended\s*\(",
    "open_legacy_entry": r"\bis_io_service_open\s*\(",
    "service_new_user_client": r"\bnewUserClient\s*\(",
    "connect_method_entry": r"\bis_io_connect_method\s*\(",
    "external_method": r"\bexternalMethod\s*\(",
    "open_result_outparam": r"\bkern_return_t\s*\*\s*result\b",
    "task_check": r"\bcurrent_task\s*\(",
    "process_name_lookup": r"\b(?:proc_name|proc_selfname|proc_best_name)\s*\(",
    "mac_open_check": r"\bmac_iokit_check_open_service\s*\(",
}
COMPILED = {name: re.compile(pattern) for name, pattern in PATTERNS.items()}


def is_target(path):
    """Select only known XNU relative directory layout, no copied helper."""
    return (path.name in TARGETS and path.parent.name == "Kernel"
            and path.parent.parent.name == "iokit")


def inspect(path):
    """Returns only fixed signal booleans, never file contents."""
    if not is_target(path) or path.is_symlink() or not path.is_file():
        return None
    try:
        size = path.stat().st_size
        if not 0 < size <= MAX_FILE_BYTES:
            return None
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return {
        "source_file": path.name,
        "symbols": {key: bool(regex.search(content))
                    for key, regex in COMPILED.items()},
    }


def scan_root(root):
    result = {"root_present": root.is_dir() and not root.is_symlink(),
              "directories_scanned": 0, "hit_directory_limit": False,
              "hit_time_limit": False, "source_candidates": []}
    if not result["root_present"]:
        return result
    started = time.monotonic()
    seen = set()
    for layout in SOURCE_LAYOUTS:
        for folder in sorted(root.glob(layout)):
            if time.monotonic() - started > MAX_SECONDS:
                result["hit_time_limit"] = True
                return result
            # Reject symlink ancestors as well as symlink source files.
            relative = folder.relative_to(root)
            if any((root / Path(*relative.parts[:i])).is_symlink()
                   for i in range(1, len(relative.parts) + 1)):
                continue
            for name in sorted(TARGETS):
                path = folder / name
                entry = inspect(path)
                if entry is not None and path not in seen:
                    seen.add(path)
                    result["source_candidates"].append(entry)
                    if len(seen) >= MAX_HITS:
                        return result
    if seen:
        return result
    for folder, dirs, files in os.walk(root, followlinks=False):
        if time.monotonic() - started > MAX_SECONDS:
            result["hit_time_limit"] = True
            break
        result["directories_scanned"] += 1
        if result["directories_scanned"] > MAX_DIRS:
            result["hit_directory_limit"] = True
            break
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS
                   and not (Path(folder) / d).is_symlink()]
        if Path(folder).name != "Kernel" or Path(folder).parent.name != "iokit":
            continue
        for name in sorted(TARGETS.intersection(files)):
            entry = inspect(Path(folder) / name)
            if entry is not None and Path(folder) / name not in seen:
                seen.add(Path(folder) / name)
                result["source_candidates"].append(entry)
                if len(result["source_candidates"]) >= MAX_HITS:
                    return result
    return result


def build_report(roots=ROOTS):
    entries = {name: scan_root(path) for name, path in roots.items()}
    count = sum(len(x["source_candidates"]) for x in entries.values())
    return {
        "schema": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "bounded_xnu_iokit_source_presence",
        "status": "SOURCE_CANDIDATES_FOUND" if count else "SOURCE_NOT_LOCATED",
        "candidate_count": count, "roots": entries,
        "tablet_contacted": False, "partitions_written": False,
        "apple_binaries_modified": False, "source_modified": False,
        "raw_source_or_paths_exported": False,
        "hook_verified": False,
        "interpretation": "Lexical presence only; review function body and ABI offline before deciding on a diagnostic patch.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = build_report()
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n",
                                           encoding="utf-8")
    print("X910 IOKit source audit:", report["status"],
          "candidates", report["candidate_count"])


if __name__ == "__main__":
    main()
