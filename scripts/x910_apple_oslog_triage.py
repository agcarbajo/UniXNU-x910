#!/usr/bin/env python3
"""Correlate native Music/AppStore/AMS failures without relying on process names.

iPadOS 27/Mandiant 0.7 currently leaves process empty for almost every
tracev3 event, but message/subsystem/category/log_type remain populated.
This tool scans the existing private Mac JSONL offline and exports bounded
redacted error excerpts and counters, not raw logs, credentials or UUIDs.
No network or tablet commands.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re

from x910_oslog_offline import best_inventory
from x910_oslog_quality import safe_snippet, window

MAX_JSONL = 2 * 1024**3
MAX_SAMPLES_PER_KIND = 12
MAX_SAMPLES_TOTAL = 72

SERVICE_RE = re.compile(
    r"AppleMediaServices|AMSBag|itunesstored|appstored|StoreKit|"
    r"AppleMusic|musicd|medialibrary|fairplay|AppStore|"
    r"com\.apple\.commerce|com\.apple\.store|com\.apple\.itunes|"
    r"com\.apple\.account|com\.apple\.akd", re.I)
FAIL_RE = re.compile(
    r"\b(error|failed|failure|denied|invalid|timeout|timed out|"
    r"unavailable|cannot|can't|could not|interrupted|refused|"
    r"missing|unsupported|not found|not entitled|no service)\b", re.I)
BAG_RE = re.compile(r"\bAMSBag|AMSBagNetworkTask|bag\.itunes|bag service|fetch.*bag\b", re.I)
FAIRPLAY_RE = re.compile(r"fairplay|FPD|DRM|license", re.I)
NETWORK_RE = re.compile(
    r"NSURLError|CFNetwork|NSURLSession|TLS|SSL|HTTP\s*[45]\d\d|"
    r"connection|network|timed out|DNS", re.I)
XPC_RE = re.compile(r"\bxpc\b|mach-lookup|bootstrap.*service|lookup.*service", re.I)
STORE_RE = re.compile(r"\bappstored\b|\bAppStore\b|\bStoreKit\b|\bstorefront\b|\biTunes\b", re.I)
MUSIC_RE = re.compile(r"\bMusic\b|\bmusicd\b|\bmedialibraryd\b|\bAppleMusic\b", re.I)

DECODER_FAILURE_RE = re.compile(
    r"^(?:Unknown shared string message|"
    r"Failed to get string message from (?:alternative )?UUIDText file:|"
    r"<Missing message data>|<decode: missing data>)", re.I)


def is_decoder_gap(row):
    """Parser reconstruction failure; not an Apple runtime service error."""
    msg = row.get("message")
    if not isinstance(msg, str):
        return False
    stripped = msg.strip()
    return (bool(DECODER_FAILURE_RE.match(stripped)) or
            (stripped.startswith("Backtrace:") and
             "Failed to get string message from UUIDText file:" in stripped))


ERROR_DOMAINS = [
    "NSURLErrorDomain", "AMSErrorDomain", "AKAuthenticationError",
    "NSCocoaErrorDomain", "NSPOSIXErrorDomain",
    "NSOSStatusErrorDomain", "NSMachErrorDomain", "ASDErrorDomain",
    "AMSError", "SKErrorDomain", "AMSBagErrorDomain",
]


def classify(row):
    subsystem = row.get("subsystem")
    if not isinstance(subsystem, str):
        subsystem = ""
    msg = row.get("message")
    if not isinstance(msg, str) or not msg:
        msg = row.get("raw_message")
    if not isinstance(msg, str):
        msg = ""
    target = bool(SERVICE_RE.search(subsystem) or SERVICE_RE.search(msg))
    if not target:
        return (), False
    kinds = []
    if BAG_RE.search(msg) or BAG_RE.search(subsystem):
        kinds.append("bag")
    if FAIRPLAY_RE.search(msg) or FAIRPLAY_RE.search(subsystem):
        kinds.append("fairplay")
    if STORE_RE.search(msg) or STORE_RE.search(subsystem):
        kinds.append("storefront")
    if MUSIC_RE.search(msg) or MUSIC_RE.search(subsystem):
        kinds.append("music")
    if NETWORK_RE.search(msg):
        kinds.append("network")
    if XPC_RE.search(msg):
        kinds.append("xpc")
    if not kinds:
        kinds.append("other_apple_service")
    log_type = str(row.get("log_type", ""))
    is_error = (not is_decoder_gap(row) and
                (log_type in ("Error", "Fault") or bool(FAIL_RE.search(msg))))
    return tuple(kinds), is_error


def redacted_excerpt(row, kinds, is_error):
    msg = row.get("message")
    if not isinstance(msg, str) or not msg:
        msg = row.get("raw_message")
    snippet = safe_snippet(msg)
    if not snippet or len(snippet) < 10:
        return None
    subsystem = row.get("subsystem")
    # Strictly constrain this field, even though the repository is private.
    if not (isinstance(subsystem, str) and subsystem.startswith("com.apple.")
            and re.fullmatch(r"com\.apple\.[A-Za-z0-9._-]{1,95}", subsystem)):
        subsystem = "unknown"
    stamp = row.get("timestamp")
    return {
        "utc": stamp[:19] if isinstance(stamp, str) and len(stamp) >= 19 else None,
        "log_type": str(row.get("log_type", ""))[:20],
        "subsystem": subsystem, "kinds": list(kinds)[:5],
        "error_like": is_error, "message_redacted": snippet,
    }


def scan(path, inv):
    start, end = window(inv)
    report = {
        "total_entries": 0, "in_capture_window": 0,
        "target_service_entries": 0, "target_error_entries": 0,
        "decoder_gap_entries": 0, "decoded_service_entries": 0,
        "kind_event_counts": {}, "kind_error_counts": {},
        "service_subsystem_counts": {}, "logtype_counts": {},
        "error_domain_mentions": {}, "examples": {},
        "named_process_matches": 0,
        "read_only": True, "raw_messages_exported": False,
    }
    kinds_count, errors_count = Counter(), Counter()
    subsystems, logtypes, domains = Counter(), Counter(), Counter()
    examples = defaultdict(list)

    for raw in path.open("r", errors="replace"):
        report["total_entries"] += 1
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        ts = row.get("timestamp")
        if start and end:
            if not isinstance(ts, str) or len(ts) < 19:
                continue
            if not start.strftime("%Y-%m-%dT%H:%M:%S") <= ts[:19] <= end.strftime("%Y-%m-%dT%H:%M:%S"):
                continue
        report["in_capture_window"] += 1
        kinds, bad = classify(row)
        if not kinds:
            continue
        report["target_service_entries"] += 1
        if is_decoder_gap(row):
            report["decoder_gap_entries"] += 1
        else:
            report["decoded_service_entries"] += 1
        report["target_error_entries"] += int(bad)
        proc = row.get("process")
        if isinstance(proc, str) and proc.strip():
            report["named_process_matches"] += 1
        sub = row.get("subsystem")
        if (isinstance(sub, str) and sub.startswith("com.apple.") and
                re.fullmatch(r"com\.apple\.[A-Za-z0-9._-]{1,95}", sub)):
            subsystems[sub] += 1
        logtypes[str(row.get("log_type",""))[:32]] += 1
        msg = row.get("message") or row.get("raw_message") or ""
        if isinstance(msg, str):
            for domain in ERROR_DOMAINS:
                if domain.lower() in msg.lower():
                    domains[domain] += 1
        for kind in kinds:
            kinds_count[kind] += 1
            if bad:
                errors_count[kind] += 1
                if len(examples[kind]) < MAX_SAMPLES_PER_KIND:
                    example = redacted_excerpt(row, kinds, bad)
                    if example is not None:
                        examples[kind].append(example)
    report["kind_event_counts"] = dict(kinds_count)
    report["kind_error_counts"] = dict(errors_count)
    report["service_subsystem_counts"] = dict(subsystems.most_common(35))
    report["logtype_counts"] = dict(logtypes)
    report["error_domain_mentions"] = dict(domains)
    report["examples"] = {name: entries for name, entries in examples.items()}
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": 1, "status": "starting",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "tablet_contacted": False,
    }
    found = best_inventory()
    if not found:
        result["status"] = "NO_LOCAL_ARCHIVE"
    else:
        directory, inv = found
        path = directory / "parsed-events-uuidtext-private.jsonl"
        if path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= MAX_JSONL:
            result.update(scan(path, inv))
            result["status"] = "COMPLETE"
        else:
            result["status"] = "WAITING_DECODE"
    (args.out / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print("Apple AMS triage:", result["status"],
          "targets", result.get("target_service_entries", 0),
          "errors", result.get("target_error_entries", 0), flush=True)


if __name__ == "__main__":
    main()
