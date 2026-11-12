#!/usr/bin/env python3
"""Compare process/string resolution before and after UUIDText on the Mac.

Reads *existing* private JSONL files only, no device, no network, no writes
outside the selected output directory. Reports key coverage, recognized
processes, message contents by high-level category and selected safely
redacted diagnostic excerpts. Does not copy identifiers, credentials or
raw log files into GitHub.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import time

from x910_oslog_offline import best_inventory

MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024
MAX_PREVIEW = 50
INTERESTING = {
    "Music", "AppStore", "amsaccountsd", "appstored", "itunesstored",
    "fairplayd.A2", "akd", "securityd", "medialibraryd",
}
TRACK = (
    "process", "process_uuid", "library", "library_uuid", "subsystem",
    "category", "message", "raw_message", "event_type", "log_type",
)
TERMS = {
    "fairplay": re.compile(r"fairplay", re.I),
    "applemediaservices": re.compile(r"AppleMediaServices|AMSBagNetworkTask|\bAMSBag\b", re.I),
    "storefront": re.compile(r"\bstorefront\b|\bAppStore\b|\bitunesstored\b", re.I),
    "music": re.compile(r"\bMusic\b|\bmusicd\b", re.I),
    "xpc_error": re.compile(r"\bxpc\b.{0,100}\b(error|fail|invalid|interrupt|denied)\b", re.I),
    "network_error": re.compile(r"\b(NSURLError|TLS|SSL|connection failed|network error|timed out)\b", re.I),
}

def safe_snippet(message):
    """Best-effort redaction; if message looks credential-bearing, drop it."""
    if not isinstance(message, str) or not message:
        return None
    text = message.replace("\r", " ").replace("\n", " ")[:600]
    dangerous = re.compile(
        r"(?i)(password|authorization:|bearer\s|cookie:|set-cookie|"
        r"session[-_ ]?token|account[-_ ]?token|authentication[-_ ]?token|"
        r"client[_-]?secret|refresh[_-]?token|access[_-]?token|private[_-]?key)"
    )
    if dangerous.search(text):
        return None
    text = re.sub(r"https?://\S+", "[url]", text, flags=re.I)
    text = re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", "[email]", text, flags=re.I)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[ip]", text)
    text = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "[uuid]", text, flags=re.I)
    text = re.sub(r"\b[0-9a-f]{20,}\b", "[hex]", text, flags=re.I)
    text = re.sub(r"\b[A-Za-z0-9_-]{45,}\b", "[long-token]", text)
    return text[:260]


def window(inv):
    try:
        start = datetime.fromisoformat(inv["created_utc"].replace("Z", "+00:00"))
        return (start - timedelta(minutes=12),
                start + timedelta(minutes=28))
    except (KeyError, TypeError, ValueError):
        return (None, None)


def scan(path, inv, *, with_previews=False):
    start, end = window(inv)
    results = {
        "rows_total": 0, "rows_in_window": 0,
        "named_process_count": 0, "interesting_process_count": {},
        "field_populated": {}, "top_event_types": {}, "top_log_types": {},
        "top_subsystems": {}, "message_keyword_counts": {},
        "sample_redacted_lines": [],
        "failed_json_rows": 0,
    }
    populated = Counter()
    processes, types, levels, subsystems, keywords = (Counter() for _ in range(5))
    previews = []
    with path.open("r", errors="replace") as file:
        for raw in file:
            results["rows_total"] += 1
            try:
                row = json.loads(raw)
            except ValueError:
                results["failed_json_rows"] += 1
                continue
            if not isinstance(row, dict):
                continue
            ts = row.get("timestamp")
            if start and end:
                if not isinstance(ts, str) or len(ts) < 19:
                    continue
                # UTC strings from the corrected parser, normalize Z only.
                if not start.strftime("%Y-%m-%dT%H:%M:%S") <= ts[:19] <= end.strftime("%Y-%m-%dT%H:%M:%S"):
                    continue
            results["rows_in_window"] += 1
            for key in TRACK:
                value = row.get(key)
                if value is not None and value != "" and value != []:
                    populated[key] += 1
            process = row.get("process")
            if isinstance(process, str) and process.strip():
                results["named_process_count"] += 1
                name = process.rsplit("/", 1)[-1]
                if name in INTERESTING:
                    processes[name] += 1
            if row.get("event_type"):
                types[str(row["event_type"])[:64]] += 1
            if row.get("log_type"):
                levels[str(row["log_type"])[:64]] += 1
            if row.get("subsystem"):
                sub = str(row["subsystem"])
                # Export only known Apple-wide subsystem roots; never raw unknowns.
                if sub.startswith("com.apple.") and len(sub) < 100:
                    subsystems[sub] += 1
            msg = row.get("message")
            if not isinstance(msg, str) or not msg:
                msg = row.get("raw_message", "")
            if not isinstance(msg, str) or not msg:
                continue
            matched = [name for name, regex in TERMS.items() if regex.search(msg)]
            for name in matched:
                keywords[name] += 1
            if matched and with_previews and len(previews) < MAX_PREVIEW:
                snippet = safe_snippet(msg)
                if snippet and len(snippet) > 9:
                    previews.append({
                        "categories": matched[:4],
                        "process_label": process.rsplit("/", 1)[-1] if isinstance(process, str) and process.rsplit("/", 1)[-1] in INTERESTING else "unknown",
                        "snippet": snippet,
                    })
    results["interesting_process_count"] = dict(processes)
    results["field_populated"] = dict(populated)
    results["top_event_types"] = dict(types.most_common(9))
    results["top_log_types"] = dict(levels.most_common(9))
    results["top_subsystems"] = dict(subsystems.most_common(20))
    results["message_keyword_counts"] = dict(keywords)
    results["sample_redacted_lines"] = previews
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"schema": 1, "status": "starting", "created_utc": datetime.now(timezone.utc).isoformat(),
              "mode": "uuidtext_decoding_comparison", "tablet_contacted": False}
    found = best_inventory()
    if not found:
        report["status"] = "NO_LOCAL_ARCHIVE"
    else:
        folder, inventory = found
        results = {}
        for label, name in (
            ("before", "parsed-events-private.jsonl"),
            ("after", "parsed-events-uuidtext-private.jsonl"),
        ):
            candidate = folder / name
            if candidate.is_file() and not candidate.is_symlink() and 0 < candidate.stat().st_size <= MAX_FILE_BYTES:
                results[label] = scan(candidate, inventory, with_previews=(label == "after"))
            else:
                results[label] = {"status": "MISSING_OR_OVERSIZE"}
        report["status"] = "COMPLETE" if "rows_total" in results.get("after", {}) else "WAITING_REPARSE"
        report["results"] = results
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("X910 log quality:", report["status"], flush=True)


if __name__ == "__main__":
    main()
