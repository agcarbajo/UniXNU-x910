#!/usr/bin/env python3
"""Prioritize missing UUIDText metadata from the X910's local OSLog JSONL.

No tablet/network access. Entire event bodies stay private on the Mac. Output
has only process-image UUIDs, OSLog counts and safe generic term frequencies.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re

from x910_oslog_offline import best_inventory


def uuid_clean(raw):
    if not isinstance(raw, str):
        return None
    compact = raw.replace("-", "").upper()
    return compact if re.fullmatch(r"[0-9A-F]{32}", compact) else None


def safe_process_name(value):
    if not isinstance(value, str) or not value:
        return None
    name = value.rsplit("/", 1)[-1]
    approved = {"Music", "AppStore", "amsaccountsd", "appstored", "itunesstored",
                "akd", "fairplayd.A2", "securityd", "launchd", "medialibraryd"}
    return name if name in approved else "other_or_unresolved"


def scan(path, inventory):
    source_start = inventory.get("created_utc", "")
    start = datetime.fromisoformat(source_start.replace("Z", "+00:00")) - timedelta(minutes=12)
    end = start + timedelta(minutes=40)
    bounds = (start.strftime("%Y-%m-%dT%H:%M:%S"),
              end.strftime("%Y-%m-%dT%H:%M:%S"))
    process_ids, library_ids, process_names, boots = (
        Counter(), Counter(), Counter(), Counter())
    terms = Counter()
    counts = Counter()
    keywords = ("AMSBagNetworkTask", "fairplay", "xpc", "network",
                "appstore", "music", "itunesstored")
    first, last = None, None
    with path.open("r", errors="replace") as f:
        for raw in f:
            counts["json_lines"] += 1
            try:
                row = json.loads(raw)
            except ValueError:
                counts["invalid_json"] += 1
                continue
            if not isinstance(row, dict):
                continue
            timestamp = row.get("timestamp")
            if not isinstance(timestamp, str) or len(timestamp) < 19:
                continue
            stamp = timestamp[:19]
            if stamp < bounds[0] or stamp > bounds[1]:
                continue
            counts["in_capture_window"] += 1
            if first is None or timestamp < first:
                first = timestamp
            if last is None or timestamp > last:
                last = timestamp
            for key, tally in (("process_uuid", process_ids),
                               ("library_uuid", library_ids)):
                name = uuid_clean(row.get(key))
                if name:
                    tally[name] += 1
            name = safe_process_name(row.get("process"))
            if name:
                process_names[name] += 1
            boot = row.get("boot_uuid")
            if isinstance(boot, str) and 1 <= len(boot) <= 80:
                boots[hashlib.sha256(boot.encode()).hexdigest()[:10]] += 1
            body = row.get("message")
            if not isinstance(body, str):
                body = row.get("raw_message")
            if isinstance(body, str):
                for term in keywords:
                    if term.lower() in body.lower():
                        terms[term] += 1

    def top_uuid(tally, maximum=30):
        return [
            {"uuid": uid, "events": n,
             "uuidtext_directory": uid[:2], "uuidtext_filename": uid[2:]}
            for uid, n in tally.most_common(maximum)
        ]

    return {
        "schema": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "offline_uuidtext_priority", "tablet_contacted": False,
        "window_start_utc": bounds[0], "window_end_utc": bounds[1],
        "first_event_utc": first, "last_event_utc": last,
        "counts": dict(counts),
        "boot_ids_sha256_10": dict(boots.most_common(12)),
        "generic_keyword_counts": dict(terms),
        "process_name_counts": dict(process_names.most_common(40)),
        "process_uuid_priority": top_uuid(process_ids),
        "library_uuid_priority": top_uuid(library_ids, 15),
        "no_raw_log_messages_exported": True,
    }


MAX_JSONL = 2 * 1024 * 1024 * 1024


def select_source(directory):
    """Prefer the approved UUIDText-decoded archive, fallback to original."""
    for filename in ("parsed-events-uuidtext-private.jsonl",
                     "parsed-events-private.jsonl"):
        path = directory / filename
        if (path.is_file() and not path.is_symlink()
                and 0 < path.stat().st_size <= MAX_JSONL):
            return path
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = {"status": "NO_LOCAL_JSONL", "tablet_contacted": False}
    found = best_inventory()
    if found:
        directory, inv = found
        path = select_source(directory)
        if path is not None:
            result = scan(path, inv)
            result["source_basename"] = path.name
            result["status"] = "COMPLETE"
    (args.out / "report.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("X910 OSLog metadata:", result["status"], flush=True)


if __name__ == "__main__":
    main()
