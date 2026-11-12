#!/usr/bin/env python3
"""Offline X910 AppleMediaServices request lifecycle from existing native OSLog.

Process names on iPadOS 27 can be missing even when subsystem/message decode.
This utility examines only current Mac-private tracev3-derived JSONL, counting
AMS bag request starts/completions and Apple-related process/XPC behavior.
No device access, network calls, Apple login, DRM changes or shell execution.
Only bounded, redacted technical excerpts are exported to GitHub.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re

import x910_oslog_offline as offline
from x910_oslog_quality import safe_snippet, window
from x910_apple_oslog_triage import is_decoder_gap

MAX_JSONL = 2 * 1024 * 1024 * 1024
MAX_PER_ROLE = 6
MAX_GENERIC = 16
MAX_TOTAL_SAMPLES = 45

SERVICE_RE = re.compile(
    r"AppleMediaServices|StoreServices|AMSBag|StoreKit|AppStore|"
    r"fairplay|itunesstored|appstored|musicd|medialibrary|"
    r"AMSCore|AMSBagNetworkTask|com\.apple\.commerce", re.I)

TASK_ID = re.compile(r"\bAMSBagNetworkTask\s*\[([A-Fa-f0-9]{6,16})\]")
AMS_BAG = re.compile(r"\bAMSBagNetworkTask\b", re.I)
ENCODE = re.compile(r"Encoding request|begin(?:ning)? request|Starting request|sending request", re.I)
FINISH = re.compile(r"\b(?:finished|completed|succeeded|success(?:fully)?|response received)\b", re.I)
FAILED = re.compile(r"\b(?:failed|failure|error|timed out|cancelled|denied|refused)\b", re.I)
XPC_LOOKUP = re.compile(r"\b(?:mach-lookup|xpc|failed lookup|bootstrap lookup)\b", re.I)
FAIRPLAY = re.compile(r"fairplay|device type|FPD|DRM", re.I)
NETWORK = re.compile(r"\b(?:NSURLSession|NSURLError|CFNetwork|HTTP|TLS|SSL|bag\.itunes|connection)\b", re.I)
STORE = re.compile(r"StoreKit|AppStore|storefront|appstored|itunesstored", re.I)
MUSIC = re.compile(r"\bMusic\b|musicd|medialibrary", re.I)


def classify(subsystem, message):
    if not isinstance(subsystem, str):
        subsystem = ""
    if not isinstance(message, str):
        message = ""
    composite = subsystem + " " + message
    if not SERVICE_RE.search(composite):
        return []
    flags = []
    if AMS_BAG.search(message):
        flags.append("bag_event")
        if ENCODE.search(message):
            flags.append("bag_start")
        if FINISH.search(message):
            flags.append("bag_finish")
        if FAILED.search(message):
            flags.append("bag_error")
    if XPC_LOOKUP.search(message):
        flags.append("xpc")
    if FAIRPLAY.search(composite):
        flags.append("fairplay")
    if NETWORK.search(message):
        flags.append("network")
    if STORE.search(composite):
        flags.append("store")
    if MUSIC.search(composite):
        flags.append("music")
    return flags or ["other_ams"]


def allow_subsystem(value):
    return (value if isinstance(value,str) and
            re.fullmatch(r"com\.apple\.[A-Za-z0-9_.-]{1,100}",value)
            else "unknown")


def analyze(path, inventory):
    start, end = window(inventory)
    counters, roles, subs, levels = (Counter() for _ in range(4))
    snippets = defaultdict(list)
    task_counts = defaultdict(Counter)
    generic = []
    for raw in path.open("r", errors="replace"):
        counters["total_rows"] += 1
        try:
            row = json.loads(raw)
        except ValueError:
            counters["bad_json"] += 1
            continue
        if not isinstance(row,dict):
            continue
        stamp = row.get("timestamp")
        if start and end and (not isinstance(stamp,str) or len(stamp)<19 or
            not start.strftime("%Y-%m-%dT%H:%M:%S") <= stamp[:19] <= end.strftime("%Y-%m-%dT%H:%M:%S")):
            continue
        counters["in_window"] += 1
        sub = row.get("subsystem")
        msg = row.get("message") or row.get("raw_message") or ""
        if not isinstance(msg,str):
            continue
        flagged = classify(sub,msg)
        if not flagged:
            continue
        counters["service_related"] += 1
        if is_decoder_gap(row):
            counters["decoder_placeholders"] += 1
            continue
        counters["decoded_service_messages"] += 1
        subs[allow_subsystem(sub)] += 1
        level = str(row.get("log_type") or "")[:30]
        levels[level] += 1
        preview = safe_snippet(msg)
        for kind in flagged:
            roles[kind] += 1
            if preview and len(preview)>9 and len(snippets[kind]) < MAX_PER_ROLE:
                snippets[kind].append({
                    "subsystem":allow_subsystem(sub), "level":level,
                    "message":preview
                })
        if preview and len(preview)>9 and len(generic)<MAX_GENERIC:
            generic.append({"subsystem":allow_subsystem(sub),
                            "level":level,"message":preview})
        if AMS_BAG.search(msg):
            task_match = TASK_ID.search(msg)
            if task_match and len(task_counts)<10000:
                tid = task_match.group(1)
                if "bag_start" in flagged:
                    task_counts[tid]["start"] += 1
                if "bag_finish" in flagged:
                    task_counts[tid]["finish"] += 1
                if "bag_error" in flagged:
                    task_counts[tid]["error"] += 1
    no_finish = sum(1 for x in task_counts.values()
                    if x["start"] and not x["finish"] and not x["error"])
    with_finish = sum(1 for x in task_counts.values()
                      if x["start"] and x["finish"])
    with_error = sum(1 for x in task_counts.values()
                     if x["start"] and x["error"])
    return {
        "rows":dict(counters),
        "roles":dict(roles),
        "subsystems":dict(subs.most_common(20)),
        "log_levels":dict(levels),
        "bag_task_ids_observed":len(task_counts),
        "bag_task_ids_start_without_finish_or_error":no_finish,
        "bag_task_ids_start_with_finish":with_finish,
        "bag_task_ids_start_with_error":with_error,
        "samples":{k:v for k,v in snippets.items()},
        "generic_decoded_samples":generic,
        "raw_logs_uploaded":False,
        "interpretation_caution":"Missing finish logs may reflect decoder gaps, sampling, or trace window boundaries; not proof of a network timeout.",
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    report = {
        "schema":1,"status":"NO_SOURCE",
        "created_utc":datetime.now(timezone.utc).isoformat(),
        "device_contacted":False,
    }
    found=offline.best_inventory()
    if found:
        folder,inventory=found
        source=folder/"parsed-events-uuidtext-private.jsonl"
        if (source.is_file() and not source.is_symlink() and
            0<source.stat().st_size<=MAX_JSONL):
            report.update(analyze(source,inventory))
            report["status"]="COMPLETE"
            report["archive_basename"]=folder.name
        else:
            report["status"]="WAITING_PARSED_JSONL"
    (args.out/"report.json").write_text(
        json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("X910 AMS lifecycle:",report["status"],
          "bag starts",report.get("roles",{}).get("bag_start",0),
          "bag finishes",report.get("roles",{}).get("bag_finish",0),
          flush=True)


if __name__=="__main__":
    main()
