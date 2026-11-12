#!/usr/bin/env python3
"""Read-only FairPlay launchd contract and already-collected OSLog correlation.

Never runs or modifies Apple binaries, license material, system configuration,
the tablet, or accounts. Bounded local inspection and sanitized summary only.
"""
import argparse
import os
import time
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import plistlib
import re

import x910_oslog_offline as offline
from x910_apple_oslog_triage import is_decoder_gap

HOME = Path.home()
ROOTS = (
    HOME / "x910-build/27/x910-payload",
    Path("/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446"),
    Path("/Volumes/DATA/Proyectos/x910/iPad OS"),
)
RELATIVE_PLISTS = (
    "System/Library/LaunchDaemons/com.apple.fairplayd.A2.plist",
    "System/Library/LaunchDaemons/com.apple.fairplayd.plist",
    "System/Library/LaunchAgents/com.apple.fairplayd.A2.plist",
)
MAX_PLIST = 256 * 1024
MAX_JSONL = 2 * 1024 * 1024 * 1024
EVENT = re.compile(r"fairplayd\.A2", re.I)
SPAWN = re.compile(r"spawn|launch(?:ed|ing)?|start(?:ed|ing)?|pid", re.I)
EXIT = re.compile(r"exit(?:ed|ing)?|exited with|status 0x|termination", re.I)
INACTIVE = re.compile(r"inactive|service stopped|service state", re.I)
THROTTLE = re.compile(r"throttl|respawn|keepalive", re.I)
XPC = re.compile(r"com\.apple\.fairplayd|mach-lookup|xpc", re.I)
SENSITIVE = re.compile(r"(?i)(token|password|account|serial|key|license|ticket|seed)")
SAFE_NAME = re.compile(r"^[a-zA-Z0-9_.-]{1,128}$")


def parse_contract(raw):
    try:
        obj = plistlib.loads(raw)
    except (ValueError, TypeError, plistlib.InvalidFileException):
        return {"valid": False}
    if not isinstance(obj, dict):
        return {"valid": False}
    ms = obj.get("MachServices") or {}
    if not isinstance(ms, dict):
        ms = {}
    return {
        "valid": True,
        "label": obj.get("Label") if SAFE_NAME.fullmatch(str(obj.get("Label", ""))) else "redacted",
        "run_at_load": obj.get("RunAtLoad", None),
        "keep_alive": obj.get("KeepAlive", None) if isinstance(obj.get("KeepAlive"), bool) else ("conditional" if isinstance(obj.get("KeepAlive"), dict) else None),
        "enable_transactions": obj.get("EnableTransactions", None),
        "enable_pressured_exit": obj.get("EnablePressuredExit", None),
        "launch_only_once": obj.get("LaunchOnlyOnce", None),
        "mach_service_names": sorted(k for k in ms if isinstance(k,str) and SAFE_NAME.fullmatch(k) and not SENSITIVE.search(k))[:15],
        "mach_service_count": len(ms),
        "has_program": bool(obj.get("Program") or obj.get("ProgramArguments")),
        "has_sockets": bool(obj.get("Sockets")),
        "has_watch_paths": bool(obj.get("WatchPaths")),
        "has_queue_directories": bool(obj.get("QueueDirectories")),
        "has_start_interval": bool(obj.get("StartInterval")),
        "has_start_calendar_interval": bool(obj.get("StartCalendarInterval")),
    }


def inspect_local_plists():
    """Search only local extracted OS trees, bounded by time/directory count."""
    found = []
    targets = {Path(p).name for p in RELATIVE_PLISTS}
    for root in ROOTS:
        if not root.is_dir() or root.is_symlink():
            continue
        beginning = time.monotonic()
        visited = 0
        for folder, dirs, files in os.walk(root, topdown=True, followlinks=False):
            visited += 1
            if visited > 12000 or time.monotonic() - beginning > 75:
                break
            dirs[:] = [d for d in dirs if d not in {
                ".git", "node_modules", "Caches", "Users", "__pycache__",
                ".venv", "DerivedData", "logs", "ams-oslog-archives",
            }]
            for name in set(files) & targets:
                path = Path(folder) / name
                if path.is_symlink() or not path.is_file():
                    continue
                if not (0 < path.stat().st_size <= MAX_PLIST):
                    continue
                contract = parse_contract(path.read_bytes())
                contract["source"] = root.name
                contract["candidate"] = name
                found.append(contract)
                if len(found) >= 24:
                    return found
    return found


def classify(message):
    if not isinstance(message, str) or not EVENT.search(message):
        return None
    if EXIT.search(message):
        return "exit"
    if INACTIVE.search(message):
        return "inactive"
    if THROTTLE.search(message):
        return "throttle"
    if SPAWN.search(message):
        return "spawn"
    if XPC.search(message):
        return "xpc"
    return "other"


def _stamp(row):
    """Accept parser time aliases and bounded ISO 8601 fractional precision."""
    for key in ("timestamp", "time", "datetime"):
        val = row.get(key)
        if isinstance(val, (int, float)) and 946684800 <= val <= 4102444800:
            return float(val)
        if not isinstance(val, str):
            continue
        # Avoid exposing raw OSLog text or private fields through error paths.
        fragment = re.match(
            r"^\s*(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d{1,20})?)",
            val)
        if not fragment:
            continue
        try:
            parsed = datetime.fromisoformat(fragment.group(1).strip()[:26])
            return parsed.replace(tzinfo=timezone.utc).timestamp()
        except (ValueError, OverflowError):
            continue
    return None


def _distribution(samples):
    if not samples:
        return {"count": 0}
    ordered = sorted(samples)
    return {
        "count": len(ordered),
        "min": round(ordered[0], 3),
        "median": round(ordered[len(ordered) // 2], 3),
        "max": round(ordered[-1], 3),
    }


def timing_summary(events):
    """Correlate label events by order, never claim proof of an actual crash."""
    if not events:
        return {"status": "NO_DECODED_TIMESTAMPS"}
    events.sort(key=lambda pair: pair[0])
    spawn_times = []
    spawn_inactive_ms = []
    observed_xpc_near_spawn = 0
    last_spawn = None
    for ts, role in events:
        if role == "spawn":
            spawn_times.append(ts)
            last_spawn = ts
        elif role in ("inactive", "exit"):
            if last_spawn is not None and 0 <= ts - last_spawn <= 1.5:
                spawn_inactive_ms.append((ts - last_spawn) * 1000)
                last_spawn = None
        elif role == "xpc" and last_spawn is not None:
            if 0 <= ts - last_spawn <= 1:
                observed_xpc_near_spawn += 1
    cadence = [
        spawn_times[i] - spawn_times[i - 1]
        for i in range(1, len(spawn_times))
        if 0 < spawn_times[i] - spawn_times[i - 1] < 300
    ]
    return {
        "status": "CORRELATED_BY_LABEL_NOT_PID",
        "spawn_to_inactive_ms": _distribution(spawn_inactive_ms),
        "spawn_to_spawn_seconds": _distribution(cadence),
        "xpc_mentions_within_1s_of_spawn": observed_xpc_near_spawn,
        "caution": "Correlated events only by decoded service name and order, not PID; "
                   "inactive is not necessarily a process exit or a failed request.",
    }


def analyze_events(path):
    counts = Counter()
    events = []
    if not path.is_file() or path.is_symlink() or not (0 < path.stat().st_size <= MAX_JSONL):
        return {"status": "UNAVAILABLE"}
    for line in path.open("r", errors="replace"):
        counts["rows"] += 1
        try:
            row = json.loads(line)
        except ValueError:
            counts["bad_json"] += 1
            continue
        if not isinstance(row, dict):
            continue
        msg = row.get("message") or row.get("raw_message") or ""
        if is_decoder_gap(row):
            if EVENT.search(msg):
                counts["decoder_gap_fairplay"] += 1
            continue
        role = classify(msg)
        if role:
            counts["fairplay_" + role] += 1
            sub = row.get("subsystem") or ""
            if sub in ("com.apple.xpc.launchd", "com.apple.launchd"):
                counts["from_launchd"] += 1
            for key in ("timestamp", "time", "datetime"):
                val = row.get(key)
                if val is not None:
                    counts["field_" + key + "_type_" + type(val).__name__] += 1
            stamp = _stamp(row)
            if stamp is not None:
                counts["timestamp_parse_success"] += 1
            else:
                counts["timestamp_parse_failed"] += 1
            if stamp is not None:
                events.append((stamp, role))
    return {"status": "COMPLETE", "counts": dict(counts),
            "timing": timing_summary(events),
            "no_exit_is_not_proof": True,
            "timing_reconstruction": "label-only correlation, not PID-matched process trace"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"schema": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
              "tablet_contacted": False, "partition_writes": False,
              "apple_binaries_executed": False, "launchd_plists": inspect_local_plists()}
    best = offline.best_inventory()
    if best:
        folder, _ = best
        report["archive_basename"] = folder.name
        report["logs"] = analyze_events(folder / "parsed-events-uuidtext-private.jsonl")
    else:
        report["logs"] = {"status": "NO_APPROVED_ARCHIVE"}
    report["conclusion"] = ("Observed clean exit requires service activation contract and "
        "per-request timing; a 0 exit alone does not establish a failed initialization.")
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("fairplay launchd diagnostics", report["logs"]["status"], len(report["launchd_plists"]))


if __name__ == "__main__":
    main()
