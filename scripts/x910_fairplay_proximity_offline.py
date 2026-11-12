#!/usr/bin/env python3
"""Offline, bounded FairPlay launchd/XPC temporal-neighborhood audit.

Reads only the approved private UUIDText-decoded X910 OSLog JSONL on the Mac.
Does not inspect DRM payloads, send commands, contact the tablet, or export
raw messages, identifiers, credentials, URLs, or exact event timestamps.
An event near a launch does not establish causation or process identity.
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from x910_oslog_offline import best_inventory
from x910_fairplay_launchd_offline import _stamp, classify
from x910_apple_oslog_triage import is_decoder_gap

MAX_JSONL_BYTES = 2 * 1024**3
MAX_CANDIDATES = 60000
MAX_ANCHORS = 1000
PROCESS_NAMES = {
    "fairplayd.A2", "fairplaydeviceidentityd", "medialibraryd",
    "amsaccountsd", "itunesstored", "appstored", "Music", "AppStore",
    "akd", "adid", "launchd", "musicd", "securityd", "trustd",
}
MARKER = re.compile(
    r"fairplayd\.A2|fairplaydeviceidentityd|AMSBagNetworkTask|"
    r"AppleMediaServices|StoreKit|IOServiceOpen|FairPlayIOKit|"
    r"AppleKeyStore|medialibraryd|itunesstored|appstored|mach-lookup|"
    r"\bxpc\b", re.I)
XPC = re.compile(r"\bxpc\b|mach-lookup|bootstrap lookup", re.I)
IOKIT = re.compile(r"IOServiceOpen|FairPlayIOKit|AppleKeyStore|IOUserClient", re.I)
BAD = re.compile(r"\bfailed\b|\berror\b|\bdenied\b|\btimeout\b|\binvalidated\b", re.I)
BAG = re.compile(r"AMSBagNetworkTask", re.I)
BAG_START = re.compile(r"encoding request|start(?:ing)? request|sending request", re.I)
BAG_END = re.compile(r"finished request|completed request|request succeeded", re.I)
STATUS_ZERO = re.compile(r"(?i)(?:status\s+0x0\b|exit(?:ed)?\s*\(?0\)?)")


def process_label(row):
    p = row.get("process") or row.get("process_name")
    if not isinstance(p, str):
        return "unresolved"
    name = p.rsplit("/", 1)[-1]
    return name if name in PROCESS_NAMES else "other"


FAIL_LOOKUP = re.compile(r"failed lookup|mach-lookup.{0,50}denied|lookup.{0,50}failed", re.I)
CONNECTION_LOST = re.compile(r"interrupted|invalidated|connection.{0,50}lost", re.I)
CODE_THREE = re.compile(r"(?:error|code)\s*(?:=|:)?\s*3\b", re.I)
ENDORSED_SUBSYSTEMS = {
    "com.apple.xpc.launchd", "com.apple.launchd",
    "com.apple.AppleMediaServices", "com.apple.StoreKit",
}


def xpc_specificity(message):
    """Categorize explicit names and failure indicators; never emit raw text."""
    if not XPC.search(message):
        return None
    lower = message.lower()
    if "com.apple.fairplayd" in lower:
        endpoint = "fairplay"
    elif "com.apple.xpc.amsengagementd" in lower:
        endpoint = "amsengagement"
    elif "fairplayd.a2" in lower:
        endpoint = "fairplay_process"
    else:
        endpoint = "other_or_unknown"
    if FAIL_LOOKUP.search(message):
        status = "lookup_failed_phrase"
    elif CONNECTION_LOST.search(message):
        status = "connection_lost_phrase"
    elif BAD.search(message):
        status = "generic_error_word"
    else:
        status = "no_error_words"
    if CODE_THREE.search(message):
        status += "_code3_mentioned"
    return endpoint + "." + status


def event_kind(message, source):
    if source == "fairplayd.A2":
        return "daemon_log"
    if BAG.search(message):
        if BAG_START.search(message):
            return "bag_start"
        if BAG_END.search(message):
            return "bag_end"
        return "bag_other"
    if IOKIT.search(message):
        return "iokit_error" if BAD.search(message) else "iokit_other"
    if XPC.search(message):
        return "xpc_error" if BAD.search(message) else "xpc_other"
    if "fairplaydeviceidentityd" in message.lower():
        return "deviceidentity_mention"
    if "medialibraryd" in message.lower():
        return "medialibrary_mention"
    return "other_apple_mention"


def near_launch(spawns, candidates):
    """Counts observations relative to unambiguously labeled launch events.

    Collapse startup log duplicates within 200ms, preserving source counts.
    No assertion of PID matching, XPC requests or successful service init.
    """
    if not spawns:
        return {"status": "NO_LAUNCH_ANCHORS"}
    times = sorted(spawns)
    distinct = []
    for ts in times:
        if not distinct or ts - distinct[-1] >= 0.2:
            distinct.append(ts)
    candidates.sort(key=lambda x: x[0])
    event_times = [v[0] for v in candidates]
    by_window = Counter()
    detailed = Counter()
    for stamp in distinct:
        lo = bisect_left(event_times, stamp - 0.5)
        hi = bisect_right(event_times, stamp + 0.5)
        for item in candidates[lo:hi]:
            ts, kind, source = item[:3]
            xpc_detail = item[3] if len(item) > 3 else None
            subsystem = item[4] if len(item) > 4 else "unresolved"
            offset = "before" if ts < stamp else "after"
            detailed[offset + "." + kind] += 1
            if xpc_detail:
                detailed[offset + ".xpc_detail." + xpc_detail] += 1
            if subsystem != "unresolved":
                detailed[offset + ".subsystem." + subsystem] += 1
            if source != "unresolved":
                detailed[offset + ".source." + source] += 1
        if lo == hi:
            by_window["no_neighbor_observation"] += 1
        else:
            by_window["has_neighbor_observation"] += 1
    return {
        "status": "LABEL_ONLY_NOT_PID_MATCHED",
        "candidate_launch_events": len(times),
        "launch_anchors_after_200ms_dedup": len(distinct),
        "windows_half_second_before_after": dict(by_window),
        "neighbor_kind_counts": dict(detailed),
        "sampling_caution": "Decoded OSLog subset only. Events can be duplicated; "
                            "process/source labels can be absent; temporal "
                            "proximity does not show a causal dependency.",
    }


def analyze(path):
    summary = Counter()
    spawn_times = []
    candidates = []
    if (path.is_symlink() or not path.is_file() or
            path.stat().st_size <= 0 or path.stat().st_size > MAX_JSONL_BYTES):
        return {"status": "UNAVAILABLE"}
    with path.open("r", errors="replace") as stream:
        for line in stream:
            summary["rows_total"] += 1
            try:
                row = json.loads(line)
            except ValueError:
                summary["invalid_json"] += 1
                continue
            if not isinstance(row, dict):
                continue
            msg = row.get("message") or row.get("raw_message") or ""
            if not isinstance(msg, str):
                continue
            source = process_label(row)
            relevant = (source in PROCESS_NAMES - {"launchd"} or
                        MARKER.search(msg) is not None)
            if not relevant:
                continue
            summary["candidate_rows"] += 1
            if is_decoder_gap(row):
                summary["decoder_placeholders"] += 1
                continue
            stamp = _stamp(row)
            if stamp is None:
                summary["timestamp_unavailable"] += 1
                continue
            if "fairplayd.A2" in msg:
                classification = classify(msg)
                if classification:
                    summary["fairplay_" + classification] += 1
                if classification == "spawn" and len(spawn_times) < MAX_ANCHORS:
                    spawn_times.append(stamp)
            if STATUS_ZERO.search(msg) and "fairplayd.A2" in msg:
                summary["clean_exit_mentions"] += 1
            specific = xpc_specificity(msg)
            if specific:
                summary["xpc_detail." + specific] += 1
            subsystem = row.get("subsystem")
            safe_subsystem = subsystem if subsystem in ENDORSED_SUBSYSTEMS else "unresolved"
            if len(candidates) < MAX_CANDIDATES:
                candidates.append((stamp, event_kind(msg, source), source,
                                   specific, safe_subsystem))
            else:
                summary["candidate_cap_hit"] += 1
    return {
        "status": "COMPLETE",
        "rows": dict(summary),
        "temporal": near_launch(spawn_times, candidates),
        "device_contacted": False,
        "raw_events_exported": False,
        "causality_proven": False,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"schema": 1,
              "created_utc": datetime.now(timezone.utc).isoformat(),
              "status": "NO_APPROVED_SOURCE",
              "device_contacted": False, "partition_writes": False}
    best = best_inventory()
    if best:
        folder, _ = best
        report["source_archive"] = folder.name
        report.update(analyze(folder / "parsed-events-uuidtext-private.jsonl"))
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("X910 FairPlay OSLog proximity:", report["status"],
          report.get("temporal", {}).get("launch_anchors_after_200ms_dedup", 0))


if __name__ == "__main__":
    main()
