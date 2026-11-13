#!/usr/bin/env python3
"""Offline metadata coverage for PID-matching original fairplayd.A2 OSLog events.

Mac-private existing decoded JSONL only. Never export raw messages, PID numbers,
account identifiers, user paths, endpoints, certificates or DRM materials.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re

import x910_oslog_offline as offline
from x910_apple_oslog_triage import is_decoder_gap
from x910_fairplay_launchd_offline import classify

MAX_BYTES = 2 * 1024**3
MAX_ROWS = 2000000
LABEL = re.compile(r"fairplayd\.A2",re.I)
PID_IN_TEXT = re.compile(r"\b(?:pid|process id)\s*(?:=|:)?\s*(\d{1,8})\b",re.I)
PID_FIELDS = ("pid","process_id","processID","processId","sender_pid",
              "sender_pid_t","process_identifier")
PROCESS_FIELDS = ("process","process_name","processName","image","executable")

def numeric_pid(value):
    if isinstance(value,int) and not isinstance(value,bool) and 0<value<100000000:
        return value
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,8}",value):
        n=int(value)
        return n if n>0 else None
    return None

def get_pid(row):
    for key in PID_FIELDS:
        n=numeric_pid(row.get(key))
        if n is not None:
            return n
    return None

def analysis(path):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_BYTES:
        return {"status":"UNAVAILABLE"}
    counts=Counter()
    spawn_ids=set()
    decoded_pids=set()
    for line in path.open("r",errors="replace"):
        counts["rows_seen"]+=1
        if counts["rows_seen"]>MAX_ROWS:
            counts["row_limit_hit"]+=1
            break
        try:
            obj=json.loads(line)
        except ValueError:
            counts["invalid_json"]+=1
            continue
        if not isinstance(obj,dict):
            continue
        message=obj.get("message") or obj.get("raw_message") or ""
        if not isinstance(message,str):
            continue
        p=obj.get("process")
        process=str(p).rsplit("/",1)[-1] if isinstance(p,str) else ""
        relevant=bool(LABEL.search(message) or LABEL.search(process))
        if not relevant:
            continue
        counts["fairplay_label_rows"]+=1
        if is_decoder_gap(obj):
            counts["decoder_placeholder_rows"]+=1
            continue
        counts["decoded_fairplay_rows"]+=1
        kind=classify(message)
        if kind:
            counts["label_class."+kind]+=1
        if isinstance(p,str) and p:
            counts["process_name_present"]+=1
            if LABEL.search(p):
                counts["process_named_fairplayd"]+=1
        else:
            counts["process_name_missing"]+=1
        for key in PID_FIELDS:
            if key in obj:
                counts["pid_field_"+key+"_present"]+=1
                if numeric_pid(obj[key]) is not None:
                    counts["pid_field_"+key+"_valid"]+=1
        pid=get_pid(obj)
        if pid is not None:
            counts["event_pid_present"]+=1
            if len(decoded_pids)<2000:
                decoded_pids.add(pid)
        from_text=PID_IN_TEXT.search(message)
        if from_text:
            counts["pid_in_decoded_message"]+=1
            if kind=="spawn" and len(spawn_ids)<2000:
                spawn_ids.add(int(from_text.group(1)))
        if kind=="spawn":
            counts["spawn_rows"]+=1
            if pid is not None:
                counts["spawn_event_pid_present"]+=1
        if kind in ("inactive","exit"):
            counts["exit_or_inactive_rows"]+=1
            if pid is not None:
                counts["exit_event_pid_present"]+=1
    return {
        "status":"COMPLETE",
        "counts":dict(counts),
        "distinct_spawn_pids_extracted":len(spawn_ids),
        "distinct_event_pid_values":len(decoded_pids),
        "spawn_pid_seen_in_event_metadata":len(spawn_ids & decoded_pids),
        "possible_pid_match":bool(spawn_ids and decoded_pids and spawn_ids & decoded_pids),
        "causal_proof":False,
        "raw_pids_or_messages_exported":False,
        "tablet_contacted":False,
        "caution":"A spawn PID observed in OSLog metadata is a candidate for process-level correlation, not proof of a FairPlay initialization failure."
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report={"schema":1,"status":"NO_APPROVED_LOGS",
            "created_utc":datetime.now(timezone.utc).isoformat(),
            "tablet_contacted":False,"raw_log_exported":False}
    found=offline.best_inventory()
    if found:
        folder,_=found
        report["archive_name"]=folder.name
        report.update(analysis(folder/"parsed-events-uuidtext-private.jsonl"))
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("X910 fairplay PID metadata:",report["status"],
          report.get("counts",{}).get("decoded_fairplay_rows",0))

if __name__=="__main__":
    main()
