#!/usr/bin/env python3
"""Compare redacted AMS setup configuration and log references from ONE helper run.

Ordinals reset on helper launch. Never combine files, sessions or processes
when associating an HTTP task with activity labels. The configuration lookup
is a helper observation. An activity match does not prove a task's URL.
"""
import argparse
import json
from pathlib import Path

CAPTURES = ("appstore_open", "appstore", "music_open", "music", "store_search", "detail")
PROCESSES = ("AppStore", "Music", "itunescloudd")


def ordinal(value):
    return type(value) is int and 1 <= value <= 64


def setup_reference(configuration):
    pairs = []
    for key in ("token-setup", "mescal-setup"):
        record = configuration.get(key) or {}
        ref = record.get("reference") or {}
        pair = (ref.get("peer"), ref.get("endpoint"))
        if record.get("state") != "finished_value" or not all(map(ordinal, pair)):
            return None
        pairs.append(pair)
    return pairs[0] if pairs[0] == pairs[1] else None


def activity_match(labels, forms, reference):
    """Report strongest consistent evidence, retaining conflicting spellings."""
    if not labels or not all(map(ordinal, labels)):
        return "unavailable"
    peer, endpoint = reference
    outcomes = set()
    for label in labels:
        candidates = [item for item in forms if item.get("endpoint") == label]
        if not candidates or not all(ordinal(item.get("peer")) for item in candidates):
            return "unavailable"
        for item in candidates:
            if item["peer"] != peer:
                outcomes.add("other")
            elif label == endpoint:
                outcomes.add("literal")
            elif item.get("punctuation_candidate") == endpoint:
                outcomes.add("punctuation")
            else:
                outcomes.add("other")
    if "other" in outcomes:
        return "ambiguous" if len(outcomes) > 1 else "other"
    return "literal" if "literal" in outcomes else "punctuation"


def compare(report):
    ref = setup_reference(report.get("configuration") or {})
    if not ref:
        return {"configuration": "unavailable_or_conflicting", "activities": []}
    activities = []
    for name in CAPTURES:
        trace = (report.get(name) or {}).get("trace") or {}
        if trace.get("query_ok") is not True:
            continue
        forms = trace.get("catalog_endpoint_forms") or {}
        for row in trace.get("catalog_error_timeline") or ():
            process = row.get("process")
            if process not in PROCESSES or row.get("status") != 500:
                continue
            labels = row.get("same_activity_itunes_endpoints")
            match = activity_match(labels, forms.get(process, {}).get("500", []), ref)
            activities.append({"capture": name, "process": process, "setup_match": match})
    return {"configuration": "both_profiles_agree", "activities": activities}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Single sanitized live-report.json")
    print(json.dumps(compare(json.loads(parser.parse_args().report.read_text())), indent=2))
