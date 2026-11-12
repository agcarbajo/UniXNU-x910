#!/usr/bin/env python3
"""Offline attribution of XPC lookup/error-3 messages in approved X910 OSLog.

Read-only Mac archive; exports static classifications, metadata coverage and
aggregate temporal rates, never exact event times, paths, raw message bodies,
Apple IDs, credentials, URLs or arbitrary service identifiers. This analysis
does not make calls to XPC or change DRM/device configuration.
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
from x910_fairplay_proximity_offline import process_label, xpc_specificity
from x910_apple_oslog_triage import is_decoder_gap

MAX_JSONL_BYTES=2*1024**3
MAX_POINTS=60000
WHITELISTED_SERVICES={
    "com.apple.fairplayd": "fairplayd",
    "com.apple.fairplayd.xpc": "fairplayd_xpc",
    "com.apple.fairplayd.versioned": "fairplayd_versioned",
    "com.apple.xpc.amsengagementd": "amsengagementd",
    "com.apple.fairplaydeviceidentityd": "fairplaydeviceidentityd",
    "com.apple.appstored": "appstored",
    "com.apple.itunesstored": "itunesstored",
}
SERVICE_TOKEN=re.compile(r"(?i)(?<![A-Za-z0-9._-])com\.apple(?:\.[A-Za-z0-9_-]{1,48}){1,5}(?![A-Za-z0-9._-])")
SAFE_SUBSYSTEM={
    "com.apple.xpc.launchd", "com.apple.launchd", "com.apple.AppleMediaServices",
    "com.apple.StoreKit", "com.apple.securityd", "com.apple.CFNetwork",
}


STATIC_APPLE_NAME = re.compile(r"^com\.apple(?:\.[a-z]{2,32}){1,5}$")
PRIVATE_WORD = re.compile(r"(?i)account|token|identifier|password|secret|serial|personal|username|deviceid")


def safe_known_name_tokens(message):
    """Allow ordinary static Apple service names, never dynamic name payloads."""
    candidates = {m.group(0).lower() for m in SERVICE_TOKEN.finditer(message)}
    return sorted(n for n in candidates if len(n)<=90 and
                  STATIC_APPLE_NAME.fullmatch(n) and not PRIVATE_WORD.search(n))


def canonical_stamp(row):
    """Use the validated decoder's numeric event 'time' before wall-clock text.

    Device boot-time timestamp text can say 1970 while the decoded numeric
    event time is already properly aligned to the capture year.
    """
    value = row.get("time")
    if isinstance(value,(int,float)) and not isinstance(value,bool) and 1609459200 <= value <= 4102444800:
        return float(value)
    parsed = _stamp(row)
    return parsed if parsed is not None and 1609459200 <= parsed <= 4102444800 else None


def service_category(message):
    matches={m.group(0).lower() for m in SERVICE_TOKEN.finditer(message)}
    if not matches:
        return "no_literal_service_name"
    exact=[label for svc,label in WHITELISTED_SERVICES.items() if svc in matches]
    if exact:
        return sorted(exact)[0]
    return "other_apple_service_name"


def merged_windows(spawns, width=0.5):
    intervals=[]
    for t in sorted(spawns):
        a,b=t-width,t+width
        if intervals and a<=intervals[-1][1]:
            intervals[-1]=(intervals[-1][0],max(b,intervals[-1][1]))
        else:
            intervals.append((a,b))
    return intervals


def temporal_contrast(spawns, events):
    if len(spawns)<2:
        return {"status":"INSUFFICIENT_SPAWNS"}
    windows=merged_windows(spawns)
    start,end=min(spawns)-0.5,max(spawns)+0.5
    if end-start>1800:
        return {"status":"TIME_DOMAIN_SPAN_TOO_WIDE", "rate_estimates_valid":False}
    in_seconds=sum(max(0,min(b,end)-max(a,start)) for a,b in windows)
    out_seconds=max(0,(end-start)-in_seconds)
    inside=0
    total=0
    ends=[b for _,b in windows]
    for t in events:
        if not start<=t<=end:
            continue
        total+=1
        i=bisect_left(ends,t)
        if i<len(windows) and windows[i][0]<=t<=windows[i][1]:
            inside+=1
    outside=total-inside
    return {
        "status":"AGGREGATE_NOT_CAUSAL",
        "lookup_events_in_observed_span":total,
        "inside_half_second_windows":inside,
        "outside_half_second_windows":outside,
        "inside_seconds":round(in_seconds,2),
        "outside_seconds":round(out_seconds,2),
        "inside_rate_per_second":round(inside/in_seconds,3) if in_seconds else None,
        "outside_rate_per_second":round(outside/out_seconds,3) if out_seconds else None,
        "note":"Windows chosen by service-label spawns, not matched PIDs; absolute "
               "rates are sensitive to missing decoded events and event duplication."
    }


def analyze(path):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_JSONL_BYTES:
        return {"status":"UNAVAILABLE"}
    counts=Counter()
    service_names=Counter()
    spawns=[]
    lookups=[]
    for line in path.open("r",errors="replace"):
        counts["rows_total"]+=1
        try:
            row=json.loads(line)
        except ValueError:
            counts["bad_json"]+=1
            continue
        if not isinstance(row,dict):
            continue
        msg=row.get("message") or row.get("raw_message") or ""
        if not isinstance(msg,str):
            continue
        # A decoder placeholder is NOT a genuine Apple service error.
        if is_decoder_gap(row):
            continue
        stamp=canonical_stamp(row)
        raw_timestamp=_stamp(row)
        if stamp is not None and raw_timestamp is not None and abs(stamp-raw_timestamp)>60:
            counts["timestamp_numeric_text_disagree_over_60s"]+=1
        if "fairplayd.A2" in msg and classify(msg)=="spawn" and stamp is not None:
            if len(spawns)<1000:
                spawns.append(stamp)
        detail=xpc_specificity(msg)
        if not detail or "lookup_failed_phrase_code3_mentioned" not in detail:
            continue
        counts["lookup_failed_code3"]+=1
        counts["service."+service_category(msg)]+=1
        for name in safe_known_name_tokens(msg):
            service_names[name]+=1
        counts["process."+process_label(row)]+=1
        subs=row.get("subsystem")
        counts["subsystem."+(subs if isinstance(subs,str) and subs in SAFE_SUBSYSTEM
                             else "other_or_unresolved")]+=1
        log_type=row.get("log_type")
        kind=str(log_type).lower() if isinstance(log_type,str) else "unresolved"
        counts["log_type."+(kind if kind in ("default","error","fault","info","debug")
                            else "unresolved")]+=1
        counts["time_parse_ok" if stamp is not None else "time_parse_missing"]+=1
        if stamp is not None and len(lookups)<MAX_POINTS:
            lookups.append(stamp)
        elif len(lookups)>=MAX_POINTS:
            counts["lookup_point_limit_hit"]+=1
    return {
        "status":"COMPLETE",
        "counts":dict(counts),
        "safe_static_apple_names":dict(service_names.most_common(12)),
        "spawns_count":len(spawns),
        "lookup_time_points":len(lookups),
        "temporal":temporal_contrast(spawns,lookups),
        "tablet_contacted":False,
        "raw_logs_exported":False,
        "interpretation":"Error 3 in a decoded XPC lookup log does not prove a "
                         "FairPlay-targeted request unless its service name is known.",
    }


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    report={"schema":1,"status":"NO_APPROVED_ARCHIVE",
            "created_utc":datetime.now(timezone.utc).isoformat(),
            "tablet_contacted":False,"partitions_written":False}
    found=best_inventory()
    if found:
        folder,_=found
        report["archive_name"]=folder.name
        report.update(analyze(folder/"parsed-events-uuidtext-private.jsonl"))
    (args.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("X910 XPC lookup attribution:",report["status"],
          report.get("counts",{}).get("lookup_failed_code3",0))


if __name__=="__main__":
    main()
