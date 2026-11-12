#!/usr/bin/env python3
"""Offline audit of original amsengagementd and launchd service registration.

Scans bounded, existing *local* X910 iPadOS trees on the Mac. No tablet
contact, no app modification, no Apple identity/credentials/DRM inspection.
Outputs file presence + safe launchd service fields, not executable bytes.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import plistlib
import stat
import time

HOME = Path.home()
SOURCE_DIRS = {
    "x910-payload": HOME / "x910-build/27/x910-payload",
    "ipados27-src": HOME / "x910-build/27/UniXNU-x910-ipados27",
    "extracted-ipsw": Path("/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446"),
    "artifacts": Path("/Volumes/DATA/Proyectos/x910/iPad OS"),
}
TARGET_BASENAMES = {
    "amsengagementd",
    "com.apple.amsengagementd.plist",
    "com.apple.xpc.amsengagementd.plist",
}
SERVICE = "com.apple.xpc.amsengagementd"
MAX_DIRS = 9000
MAX_SECONDS = 75
MAX_MATCHES = 40
MAX_PLIST_BYTES = 2 * 1024 * 1024


def inspect_plist(path):
    if (path.is_symlink() or not path.is_file() or
            path.stat().st_size > MAX_PLIST_BYTES):
        return {"valid": False}
    try:
        with path.open("rb") as f:
            obj = plistlib.load(f)
        if not isinstance(obj, dict):
            return {"valid": False}
        services = obj.get("MachServices")
        if not isinstance(services, dict):
            services = {}
        label = obj.get("Label")
        argv = obj.get("ProgramArguments")
        program = obj.get("Program")
        if isinstance(argv, list) and argv and isinstance(argv[0], str):
            binary = argv[0].rsplit("/", 1)[-1]
        elif isinstance(program, str):
            binary = program.rsplit("/", 1)[-1]
        else:
            binary = None
        return {
            "valid": True,
            "label_matches_amsengagementd": (
                isinstance(label, str) and "amsengagement" in label.lower()),
            "exact_xpc_service_declared": SERVICE in services,
            "mach_services_count": len(services),
            "has_program": bool(program or argv),
            "program_basename_is_amsengagementd": binary == "amsengagementd",
            "run_at_load": obj.get("RunAtLoad") is True,
            "keep_alive": obj.get("KeepAlive") is True,
        }
    except (OSError, ValueError, TypeError, plistlib.InvalidFileException):
        return {"valid": False}


def scan_source(name, root):
    record = {"source": name, "present": root.is_dir(), "matches": [],
              "directories_visited": 0, "bounded": True}
    if not root.is_dir() or root.is_symlink():
        return record
    started = time.monotonic()
    # Search basenames only; do not open raw binaries, account material or
    # unrelated plist content.
    for directory, dirs, files in os.walk(root, topdown=True, followlinks=False):
        record["directories_visited"] += 1
        if (record["directories_visited"] > MAX_DIRS or
                time.monotonic() - started > MAX_SECONDS or
                len(record["matches"]) >= MAX_MATCHES):
            break
        dirs[:] = [d for d in dirs if d not in {
            ".git", "node_modules", ".build", "__pycache__", "DerivedData",
            "Caches", "Library", "Users", "private", ".venv"
        }]
        for filename in files:
            if filename not in TARGET_BASENAMES:
                continue
            path = Path(directory) / filename
            if path.is_symlink() or not path.is_file():
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            row = {
                "relative": str(path.relative_to(root))[:300],
                "size_bytes": st.st_size,
                "binary_present": filename == "amsengagementd",
            }
            if filename.endswith(".plist"):
                row["launchd"] = inspect_plist(path)
            record["matches"].append(row)
    record["scan_truncated"] = (record["directories_visited"] >= MAX_DIRS or
                                time.monotonic() - started > MAX_SECONDS or
                                len(record["matches"]) >= MAX_MATCHES)
    return record


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": 1, "status": "COMPLETE", "mode": "offline_amsengagementd",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "tablet_contacted": False, "partitions_modified": False,
        "sources": [scan_source(name, root) for name, root in SOURCE_DIRS.items()],
    }
    result["executable_found"] = any(
        m["binary_present"]
        for src in result["sources"] for m in src["matches"])
    result["exact_xpc_service_found"] = any(
        m.get("launchd", {}).get("exact_xpc_service_declared", False)
        for src in result["sources"] for m in src["matches"])
    (args.out / "report.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print("X910 amsengagementd offline: executable", result["executable_found"],
          "service", result["exact_xpc_service_found"], flush=True)


if __name__ == "__main__":
    main()
