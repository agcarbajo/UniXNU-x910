#!/usr/bin/env python3
"""Identify exact missing UUIDText and DSC references in native Apple OSLog.

Mandiant's 0.7.0 output may say 'Failed to get string message from
UUIDText file: ...' or 'Unknown shared string message'. Those are errors of
log RECONSTRUCTION, not evidence of failing Apple services. Rank missing
UUIDText by actual error frequency and count DSC-dependent messages.

All work is offline on already-private JSONL. Only UUIDs and aggregate
counts are exported, never raw messages, credentials or identifiers.
"""
from collections import Counter
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import re

from x910_oslog_offline import best_inventory
from x910_oslog_quality import window

MAX_JSONL_BYTES = 2 * 1024**3
MISSING_UUID_RE = re.compile(
    r"Failed to get string message from UUIDText file:\s*[\[<\"']?"
    r"([0-9a-fA-F-]{32,36})", re.I)
INTERESTING_SUB = re.compile(
    r"AppleMediaServices|StoreKit|storekit|AppStore|appstored|"
    r"medialibrary|Music|itunes|FairPlay|fairplay|accounts", re.I)


def clean_uuid(raw):
    if not isinstance(raw, str):
        return None
    value = raw.replace("-", "").upper()
    return value if re.fullmatch(r"[0-9A-F]{32}", value) else None


def scan(path, inventory):
    start, end = window(inventory)
    count = Counter()
    global_missing, targeted_missing = Counter(), Counter()
    targeted_shared, target_subsystems = Counter(), Counter()
    for raw in path.open("r", errors="replace"):
        count["lines_total"] += 1
        try:
            row = json.loads(raw)
        except ValueError:
            count["invalid_json"] += 1
            continue
        if not isinstance(row, dict):
            continue
        stamp = row.get("timestamp")
        if start and end and (
                not isinstance(stamp, str) or len(stamp) < 19 or
                not start.strftime("%Y-%m-%dT%H:%M:%S") <= stamp[:19] <= end.strftime("%Y-%m-%dT%H:%M:%S")):
            continue
        count["window_rows"] += 1
        message = row.get("message")
        if not isinstance(message, str):
            message = ""
        subsystem = row.get("subsystem")
        sub = subsystem if isinstance(subsystem, str) else ""
        interesting = bool(INTERESTING_SUB.search(sub))
        if interesting:
            count["interesting_subsystem_rows"] += 1
        for match in MISSING_UUID_RE.finditer(message):
            uid = clean_uuid(match.group(1))
            if uid:
                count["missing_uuid_messages"] += 1
                global_missing[uid] += 1
                if interesting:
                    targeted_missing[uid] += 1
        if "Unknown shared string message" in message:
            count["unknown_shared_messages"] += 1
            if interesting:
                targeted_shared[sub[:95]] += 1
                count["interesting_unknown_shared_messages"] += 1
        if interesting:
            target_subsystems[sub[:95]] += 1
    def top_missing(c, limit=60):
        return [{"uuid": uuid, "prefix": uuid[:2], "filename": uuid[2:],
                 "references": n} for uuid, n in c.most_common(limit)]
    return {
        "schema": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "missing_uuidtext_and_dsc_priority",
        "tablet_contacted": False,
        "counts": dict(count),
        "missing_uuid_top": top_missing(global_missing),
        "apple_subsystem_missing_uuid_top": top_missing(targeted_missing),
        "apple_unknown_shared_subsystems": dict(targeted_shared.most_common(30)),
        "target_subsystem_event_counts": dict(target_subsystems.most_common(30)),
        "note": "Missing UUIDText/shared string reports are decoder gaps, not necessarily service failures",
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    summary={"status":"NO_LOCAL_LOGS","tablet_contacted":False}
    found=best_inventory()
    if found:
        folder,inventory=found
        source=folder/"parsed-events-uuidtext-private.jsonl"
        if source.is_file() and not source.is_symlink() and 0 < source.stat().st_size <= MAX_JSONL_BYTES:
            summary=scan(source,inventory)
            summary["status"]="COMPLETE"
            # Save the selection for the next bounded, explicitly triggered
            # device read. Filenames and UUIDs only, no user identifiers.
            private=folder/"missing-string-priority.json"
            private.write_text(json.dumps(summary,indent=2)+"\n")
            private.chmod(0o600)
        else:
            summary["status"]="WAITING_DECODE"
    (args.out/"report.json").write_text(json.dumps(summary,indent=2)+"\n")
    print("X910 missing strings:",summary["status"],
          summary.get("counts",{}).get("interesting_unknown_shared_messages",0),
          flush=True)


if __name__=="__main__":
    main()
