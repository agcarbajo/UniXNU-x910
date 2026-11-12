#!/usr/bin/env python3
"""Extract minimal sanitised system error clues from offline X910 OSLog.

Reads a previously decoded, owner-private JSONL on the Mac. It never contacts
the device/network, never emits full logs, and aggressively masks URLs, paths,
long identifiers, quoted values and common credential/identity fields.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
import argparse
import json
from pathlib import Path
import re

from x910_oslog_offline import best_inventory
from x910_oslog_uuid_priority import uuid_clean

PATTERNS = {
    "fairplay": re.compile(r"\bfairplay", re.I),
    "ams_bag_task": re.compile(r"AMSBagNetworkTask", re.I),
    "appstore": re.compile(r"\bAppStore\b", re.I),
    "music": re.compile(r"\bMusic\b", re.I),
    "network_error": re.compile(r"(NSURLError|network.*error|TLS.*error|handshake.*fail)", re.I),
    "xpc_problem": re.compile(r"\bxpc\b.{0,90}\b(error|invalid|interrupted|fail)", re.I),
}
MAX_PER_CATEGORY = 12
MAX_MESSAGE = 210


def scrub(message):
    if not isinstance(message, str):
        return ""
    text = message.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    text = re.sub(r"(?i)\bhttps?://[^\s]+", "[URL]", text)
    text = re.sub(r"(?i)\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[EMAIL]", text)
    text = re.sub(r"(?i)\b(?:token|secret|password|credential|bearer|cookie|session|serial|udid|authorization|user(?:name)?|account|key)\s*[:=]\s*[^,;\s]+", "[SENSITIVE_FIELD]", text)
    text = re.sub(r"(?i)\b(?:/Users|/private|/var|/System)/[^\s,;]+", "[PATH]", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[IP]", text)
    text = re.sub(r"\b(?:[A-Fa-f0-9]{20,}|[A-Za-z0-9+/]{45,}={0,2})\b", "[LONG_VALUE]", text)
    text = re.sub(r"\b\d{6,}\b", "[NUMBER]", text)
    text = re.sub(r"""(["'])[^\1]{8,}?\1""", "[QUOTED_VALUE]", text)
    return text[:MAX_MESSAGE]


def excerpt_from_jsonl(path, inventory):
    stamp = datetime.fromisoformat(inventory["created_utc"].replace("Z", "+00:00"))
    beginning = (stamp - timedelta(minutes=12)).strftime("%Y-%m-%dT%H:%M:%S")
    ending = (stamp + timedelta(minutes=28)).strftime("%Y-%m-%dT%H:%M:%S")
    counters = Counter()
    selected = defaultdict(list)
    with path.open("r", errors="replace") as stream:
        for line in stream:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if not isinstance(item, dict):
                continue
            iso = item.get("timestamp")
            if not isinstance(iso, str) or not beginning <= iso[:19] <= ending:
                continue
            raw = item.get("message")
            if not isinstance(raw, str):
                raw = item.get("raw_message")
            if not isinstance(raw, str):
                continue
            for name, regex in PATTERNS.items():
                if regex.search(raw):
                    counters[name] += 1
                    if len(selected[name]) < MAX_PER_CATEGORY:
                        selected[name].append({
                            "utc": iso[:30],
                            "process_binary_uuid": uuid_clean(item.get("process_uuid")),
                            "text_redacted": scrub(raw),
                        })
    return {
        "status": "COMPLETE", "mode": "offline_restricted_error_excerpts",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "window_start_utc": beginning, "window_end_utc": ending,
        "match_counts": dict(counters), "excerpts": dict(selected),
        "raw_messages_uploaded": False, "tablet_contacted": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = {"status": "NO_LOCAL_EVENTS", "tablet_contacted": False}
    found = best_inventory()
    if found:
        directory, inv = found
        path = directory / "parsed-events-private.jsonl"
        if path.is_file() and not path.is_symlink() and path.stat().st_size:
            result = excerpt_from_jsonl(path, inv)
    (args.out / "report.json").write_text(json.dumps(
        result, ensure_ascii=False, indent=2) + "\n")
    print("X910 sanitized OSLog excerpt:", result["status"], flush=True)


if __name__ == "__main__":
    main()
