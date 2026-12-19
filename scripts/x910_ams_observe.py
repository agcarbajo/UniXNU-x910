#!/usr/bin/env python3
"""Bounded, signed-out AMS/App Store/Music lifecycle check on approved use28.

Reads only redacted OSLog *statistics* from the already-installed helper.
No raw Apple logs, URLs, device IDs, account information, keychain contents
or DRM/entitlement material are exported. No ESP/iPadOS-root/Data writes.
Only the preapproved boot, app opening and return-to-TWRP are performed.
"""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import time

import x910_services_live as base
import x910_services_stack as stack


def now():
    return datetime.now(timezone.utc).isoformat()


WHITELIST = ("Music", "AppStore", "amsaccountsd", "appstored", "itunesstored")
ERROR_CODES = ("-1009", "-1001", "-1004", "-1200", "-1202", "-1203", "401", "403", "429", "500", "503")
CATEGORIES = {
    "bag_task_start": re.compile(r"AMSBagNetworkTask.*(Encoding request|Starting|Sending|begin)", re.I),
    "bag_task_end": re.compile(r"AMSBagNetworkTask.*(Finished|Completed|Succeeded)", re.I),
    "bag_task_failure": re.compile(r"AMSBagNetworkTask.*(Failed|Error|cancel)", re.I),
    "network_error": re.compile(r"(NSURLError|network error|connection timed out|handshake failed|TLS error)", re.I),
    "xpc_problem": re.compile(r"(xpc.*(interrupted|invalidated|error)|mach-lookup.*denied)", re.I),
    "storefront": re.compile(r"(storefront|AMSBag|catalog)", re.I),
}
NATIVE_AMS_STAGES = frozenset({
    "hardware_info", "hardware_info_missing", "mescal_entitlement_missing",
    "sap_context_missing", "sap_session_invalid", "sap_prime_failed", "sap_init",
    "sap_prime", "fpdi_full_unsupported", "fpdi_headers_failed",
    "mescal_generate_failed", "mescal_headers_failed", "sap_response_missing",
    "mescal_signature_failed", "fairplay_mescal_failed", "mescal_session_failed",
    "mescal_signature_absent", "token_encoder_error", "token_encoding_failed",
})
CATALOG_ITEMS = {
    "appstore": ("AppStore", "itms-apps://apps.apple.com/es/app/apple-books/id364709193"),
    "music": ("Music", "music://music.apple.com/es/artist/johann-sebastian-bach/11862"),
}
STORE_PROCESSES = frozenset({
    "AppStore", "jetpackassetd", "storekitd", "appstored", "amsaccountsd",
    "accountsd", "itunesstored", "fairplayd.A2", "Music", "musicd", "itunescloudd",
})
CATALOG_PROCESSES = STORE_PROCESSES | {
    "mediaplaybackd", "x910-helper",
    "Books", "iBooks", "bookassetd", "Podcasts", "podcastsd", "MobileStore", "Store",
}
STORE_STAGES = frozenset({
    "guid_bag_absent", "guid_not_added", "storefront_absent", "prewarm",
    "prewarm_cancel", "app_sso", "local_storefront_absent",
})
STORE_PROBE_STATES = frozenset({
    "available", "available_es", "absent", "framework_unavailable",
    "getter_unavailable", "objc_exception", "pending", "not_started",
})

TIMED_AMS_FAILURES = frozenset({"hardware_info", "mescal_session_failed", "token_encoding_failed", "sap_context_missing"})
ACTIVITY_GROUP = r"(?:[1-9]|[1-9][0-9]|1[01][0-9]|12[0-8]|none|unavailable)"

def summarize_transport_tasks(tasks):
    lifecycle = Counter()
    responses = Counter()
    errors = Counter()
    request_statuses = Counter()
    connection_statuses = Counter()
    for stages in tasks.values():
        lifecycle["resumed"] += "resumed" in stages
        lifecycle["reported_http_success"] += any(
            re.match(r"(?:http_response|summary) status=2\d\d\b", stage) for stage in stages)
        lifecycle["cache_hit"] += any(stage.endswith("source=cache") for stage in stages)
        success = "finished_successfully" in stages
        failure = any(stage.startswith("finished_with_error") for stage in stages)
        lifecycle["completed_without_error"] += success
        lifecycle["completed_with_error"] += failure
        completion = "unobserved"
        if failure and success:
            completion = "mixed"
        elif failure:
            completion = "error"
        elif success:
            completion = "ok"
        urls = [stage.removeprefix("request_url ") for stage in stages if stage.startswith("request_url ")]
        for stage in stages:
            if stage.startswith("summary "):
                status = stage.removeprefix("summary ")
                status, _, service = status.partition(" connection_service=")
                responses[f"{status} completion={completion}"] += 1
                if service:
                    connection_statuses[f"{status} service={service}"] += 1
                if len(urls) == 1:
                    request_statuses[f"{status} {urls[0]}"] += 1
                for error in stages:
                    if error.startswith("finished_with_error code="):
                        errors[f"{status} {error.removeprefix('finished_with_error ')}"] += 1
    result = {"observed": len(tasks), **lifecycle, "status_by_completion": dict(responses)}
    if errors:
        result["status_by_error"] = dict(errors)
    if request_statuses:
        result["status_by_request"] = dict(request_statuses)
    if connection_statuses:
        result["status_by_connection"] = dict(connection_statuses)
    return result


def catalog_error_timeline(tasks, task_times, stage_times, task_groups, first_failure_groups, endpoint_groups):
    """Compare local failures and network errors across a single capture.

    All events come from the same device clock. A summary is a separate
    observation from a response and may arrive after the task completes.
    """
    statuses = {"summary status=401 source=network": 401, "summary status=500 source=network": 500}
    rows = []
    for process, stages in stage_times.items():
        for stage, timestamp in stages.items():
            rows.append(({"process": process, "first_failure": stage}, {"at_ms": timestamp}))
    for process, timed_tasks in task_times.items():
        for task, events in timed_tasks.items():
            summaries = [stage for stage in tasks[process][task] if stage.startswith("summary ")]
            if len(summaries) != 1 or summaries[0] not in events:
                continue
            status = statuses.get(summaries[0].partition(" connection_service=")[0])
            if status is None:
                continue
            times = {"summary_ms": events[summaries[0]]}
            for key, event in (("resume_ms", "resumed"), ("response_ms", f"http_response status={status}"),
                               ("cancel_ms", "finished_with_error code=-999"), ("finish_ms", "finished_successfully")):
                if event in events:
                    times[key] = events[event]
            row = {"process": process, "status": status}
            network = task_groups.get(process, {}).get(task)
            if network:
                row["first_failure_activity"] = activity_relationships(
                    network, first_failure_groups.get(process, {}))
                # Join only numbered activities within the same process and HTTP
                # status. Several AMS destinations can share one activity.
                groups = endpoint_groups.get((process, status), {})
                if groups:
                    row["same_activity_itunes_endpoints"] = sorted({
                        endpoint for group, _ in network for endpoint in groups.get(group, ())
                    })
            rows.append((row, times))
    if not rows:
        return []
    rows.sort(key=lambda pair: min(pair[1].values()))
    start = min(rows[0][1].values())
    return [
        {**row, **{key: round((timestamp - start) / 1000, 3) for key, timestamp in times.items()}}
        for row, times in rows
    ]


def summarize_401_timing(tasks, task_times, stage_times):
    result = []
    for task, events in task_times.items():
        if not any(
            stage.partition(" connection_service=")[0] == "summary status=401 source=network"
            for stage in tasks[task]
        ):
            continue
        response = events.get("http_response status=401")
        anchor = response if response is not None else events.get("resumed")
        if anchor is None:
            continue
        record = {
            "anchor": "response" if response is not None else "resume",
            "first_local_failure_ms": {
                stage: round((time_us - anchor) / 1000, 3)
                for stage, time_us in stage_times.items()
            },
        }
        for label, event in (("resume_ms", "resumed"), ("cancel_ms", "finished_with_error code=-999")):
            if event in events and (label != "resume_ms" or response is not None):
                record[label] = round((events[event] - anchor) / 1000, 3)
        result.append((anchor, record))
    return [record for _, record in sorted(result, key=lambda pair: pair[0])]


def activity_relationships(network, failure_groups):
    absent = {None, "none", "unavailable"}
    network_groups = {group for group, _ in network} - absent
    network_parents = {parent for _, parent in network} - absent
    failures = {}
    relationships = {}
    for stage, pairs in failure_groups.items():
        groups = {group for group, _ in pairs} - absent
        parents = {parent for _, parent in pairs} - absent
        if network_groups & groups:
            state = "shared_activity"
        elif network_groups and groups:
            state = "different_activities"
        else:
            state = "unavailable"
        failures[stage] = state
        if (network_groups & parents) or (groups & network_parents):
            relationships[stage] = "direct_parent"
        elif network_parents & parents:
            relationships[stage] = "shared_parent"
        elif network_parents and parents:
            relationships[stage] = "different_parents"
        else:
            relationships[stage] = "unavailable"
    report = {
        "network_activity_groups": len(network_groups),
        "network_no_activity_observed": any(group == "none" for group, _ in network),
        "failure_stages": failures,
    }
    if any(parent is not None for _, parent in network):
        report["network_parent_groups"] = len(network_parents)
        report["failure_parent_relations"] = relationships
    return report


def summarize_401_activity(tasks, task_groups, failure_groups):
    return [
        activity_relationships(task_groups.get(task, set()), failure_groups)
        for task, stages in tasks.items()
        if any(stage.partition(" connection_service=")[0] == "summary status=401 source=network"
               for stage in stages)
    ]


def catalog_reference(response):
    """Require one completed stock URL lookup and a single bounded local reference."""
    if not response:
        return None
    finished = re.findall(
        r"^X910HELPER \d+\.\d+ amsbag phase=([a-z_]+) active=([01]) elapsed=[0-9.]+ "
        r"value=([01]) error=([01]) domain=([A-Za-z]+) code=(-?\d+)$", response, re.M)
    refs = re.findall(r"^X910HELPER \d+\.\d+ amsbag reference (.*)$", response, re.M)
    if finished != [("finished_value", "0", "1", "0", "none", "0")] or len(refs) != 1:
        return None
    match = re.fullmatch(r"peer=([1-9]|[1-5][0-9]|6[0-4]) endpoint=([1-9]|[1-5][0-9]|6[0-4])", refs[0])
    return {"peer": int(match[1]), "endpoint": int(match[2])} if match else None


def sanitized_oslog(response):
    """Parse log event lines in memory; do not return or save raw text."""
    if not response:
        return {"query_ok": False, "log_lines": 0}
    by_process = Counter()
    by_kind = Counter()
    by_code = Counter()
    native_stages = Counter()
    native_process_stages = {}
    native_statuses = {}
    native_errors = {}
    store_stages = {}
    catalog_transport = {}
    catalog_tasks = {}
    catalog_task_times = {}
    catalog_stage_times = {}
    catalog_task_groups = {}
    catalog_failure_groups = {}
    first_failure_groups = {}
    activity_control = {}
    activity_control_parents = {}
    catalog_statuses = {}
    catalog_routes = {}
    catalog_endpoints = {}
    endpoint_groups = {}
    catalog_bag_matches = {}
    endpoint_forms = {}

    def observe_failure(process, name, timestamp, activity, parent):
        if activity:
            catalog_failure_groups.setdefault(process, {}).setdefault(name, set()).add((activity, parent))
        if not timestamp:
            return
        times = catalog_stage_times.setdefault(process, {})
        time_us = int(timestamp)
        first = first_failure_groups.setdefault(process, {})
        if name not in times or time_us < times[name]:
            times[name] = time_us
            first[name] = set()
        if time_us == times[name] and activity:
            first[name].add((activity, parent))

    counts = None
    stream_error = None
    native_snapshot = None
    entry_header_samples = []
    summary_fields = {
        "events": "seen_by_stream", "lines": "decoded_lines",
        "imagepath": "imagepath", "proc_name": "proc_name_fallback",
        "unresolved_pid": "unresolved_pid", "unknown_sampled": "unknown_sampled",
        "unknown_suppressed": "unknown_suppressed",
        "name_mismatch": "name_mismatch", "filtered": "filtered",
        "bad_entry": "bad_entry", "bad_offset": "bad_offset",
        "bad_header": "bad_header", "bad_timestamp": "bad_timestamp",
        "decode_error": "decode_error",
    }
    lines = 0
    for line in response.splitlines():
        if " log event=" not in line:
            control = re.fullmatch(
                rf"X910HELPER \d+\.\d+ catalogactivitycontrol marker=(outside|group_a1|group_a2|group_b|child_a) "
                rf"activity=({ACTIVITY_GROUP})(?: parent=({ACTIVITY_GROUP}))?",
                line)
            if control:
                activity_control.setdefault(control[1], set()).add(control[2])
                if control[3]:
                    activity_control_parents.setdefault(control[1], set()).add(control[3])
            stage = re.fullmatch(
                r"X910HELPER \d+\.\d+ amsfailure stage=([a-z_]+)(?: status=(-?\d{1,11}))?"
                rf"(?: process=([A-Za-z0-9._]+)(?: event_us=([0-9]{{15,16}}))?"
                rf"(?: activity=({ACTIVITY_GROUP})(?: parent=({ACTIVITY_GROUP}))?)?)?",
                line)
            if stage and stage[1] in NATIVE_AMS_STAGES:
                native_stages[stage[1]] += 1
                if stage[2] is not None:
                    native_statuses.setdefault(stage[1], Counter())[stage[2]] += 1
                if stage[3] in CATALOG_PROCESSES:
                    native_process_stages.setdefault(stage[3], Counter())[stage[1]] += 1
                    if stage[1] in TIMED_AMS_FAILURES:
                        observe_failure(stage[3], stage[1], stage[4], stage[5], stage[6])
            error = re.fullmatch(
                r"X910HELPER \d+\.\d+ amserror domain=(AMSErrorDomain|NSURLErrorDomain) code=(-?\d{1,11})",
                line)
            if error:
                native_errors.setdefault(error[1], Counter())[error[2]] += 1
            store = re.fullmatch(
                r"X910HELPER \d+\.\d+ storetrace process=([A-Za-z0-9._]+) stage=([a-z_]+)"
                rf"(?: event_us=([0-9]{{15,16}}) activity=({ACTIVITY_GROUP}) parent=({ACTIVITY_GROUP}))?",
                line)
            if store and store[1] in STORE_PROCESSES and store[2] in STORE_STAGES:
                store_stages.setdefault(store[1], Counter())[store[2]] += 1
                if store[2] in ("storefront_absent", "local_storefront_absent"):
                    observe_failure(store[1], store[2], store[3], store[4], store[5])
            transport = re.fullmatch(
                r"X910HELPER \d+\.\d+ catalogtransport process=([A-Za-z0-9._]+) "
                r"stage=(resumed|upload_started|finished_with_error(?: code=-?\d{1,10})?|finished_successfully|"
                r"challenge_invalid|challenge_received|challenge_cancelled|challenge_answered|"
                r"task_cancelling|aos_cancel|sso_fallback|sso_no_credentials|sso_cancel|request_url_unavailable|"
                r"request_url service=(?:bag|appstore|music|books|podcasts|itunes|apple_other|other|unavailable)"
                r" route=(?:media_token|storefront|device_info|bag|catalog|mzstore|commerce|other|unavailable)|"
                r"sso_manage(?: status=[1-5][0-9]{2} service=(?:bag|appstore|music|books|podcasts|itunes|apple_other|other|unavailable))?|"
                r"http_response status=[1-5][0-9]{2}|summary status=(?:0|[1-5][0-9]{2}) source=(?:cache|network|unknown)"
                r"(?: connection_service=(?:bag|appstore|music|books|podcasts|itunes|apple_other))?)"
                rf"(?: task=(0|[1-9]|[1-5][0-9]|6[0-4])(?: event_us=([0-9]{{15,16}}))?"
                rf"(?: activity=({ACTIVITY_GROUP})(?: parent=({ACTIVITY_GROUP}))?)?)?",
                line)
            if transport and transport[1] in CATALOG_PROCESSES:
                catalog_transport.setdefault(transport[1], Counter())[transport[2]] += 1
                if transport[3] and transport[3] != "0":
                    catalog_tasks.setdefault(transport[1], {}).setdefault(transport[3], set()).add(transport[2])
                    if transport[4]:
                        times = catalog_task_times.setdefault(transport[1], {}).setdefault(transport[3], {})
                        time_us = int(transport[4])
                        times[transport[2]] = min(time_us, times.get(transport[2], time_us))
                    transport_stage = transport[2].partition(" connection_service=")[0]
                    if transport[5] and transport_stage in (
                        "resumed", "summary status=401 source=network", "http_response status=401", "finished_with_error code=-999",
                        "summary status=500 source=network", "http_response status=500", "finished_successfully",
                    ):
                        catalog_task_groups.setdefault(transport[1], {}).setdefault(transport[3], set()).add((transport[5], transport[6]))
            status = re.fullmatch(
                r"X910HELPER \d+\.\d+ catalogstatus process=([A-Za-z0-9._]+) "
                r"service=(bag|appstore|music|books|podcasts|itunes|apple_other|other|unavailable) status=([1-5][0-9]{2})"
                r"(?: route=(media_token|storefront|device_info|bag|catalog|mzstore|commerce|other|unavailable)"
                r"(?: origin=(token|lookup|bag|itunes_root|buy|search|account|library|other|unavailable)"
                r" endpoint=(0|[1-9]|[1-5][0-9]|6[0-4])"
                r"(?: published_origin=([01]) published_path=([01]))?)?)?"
                rf"(?: activity=({ACTIVITY_GROUP}) parent=({ACTIVITY_GROUP}))?"
                r"(?: peer=(0|[1-9]|[1-5][0-9]|6[0-4]) punctuation_candidate=(0|[1-9]|[1-5][0-9]|6[0-4]))?",
                line)
            if status and status[1] in CATALOG_PROCESSES:
                catalog_statuses.setdefault(status[1], {}).setdefault(status[2], Counter())[status[3]] += 1
                if status[4] is not None:
                    routes = catalog_routes.setdefault(status[1], {}).setdefault(status[2], {})
                    routes.setdefault(status[4], Counter())[status[3]] += 1
                if status[5] is not None:
                    endpoints = catalog_endpoints.setdefault(status[1], {}).setdefault(status[2], {})
                    endpoints.setdefault(f"{status[5]}:{status[6]}", Counter())[status[3]] += 1
                if status[7] is not None and status[2] == "itunes" and status[6] != "0":
                    matches = catalog_bag_matches.setdefault(status[1], {})
                    matches[status[6]] = {"origin": status[7] == "1", "path": status[8] == "1"}
                    if status[11] and status[11] != "0":
                        forms = endpoint_forms.setdefault(status[1], {}).setdefault(status[3], set())
                        forms.add((int(status[6]), int(status[11]), int(status[12])))
                    if status[9] and status[9].isdigit():
                        groups = endpoint_groups.setdefault((status[1], int(status[3])), {})
                        groups.setdefault(status[9], set()).add(int(status[6]))
            if "oslog: symbols missing" in line:
                stream_error = "symbols_missing"
            elif "oslog: no stream" in line:
                stream_error = "no_stream"
            elif "amsdiag no capture" in line:
                stream_error = "no_capture"
            elif "amsdiag stream unavailable" in line:
                stream_error = "no_stream"
            snapshot = re.search(r"\bamsdiag snapshot active=([01]) lines=(\d+)\s*$", line)
            if snapshot:
                native_snapshot = {"active": snapshot[1] == "1", "lines": int(snapshot[2])}
            # Parse the helper's existing final report verbatim into numeric
            # counters; never retain or export raw line contents.
            if re.search(r"\boslog(?:bg)?\s+\d+ s\s+", line) and " events " in line:
                count_values = {}
                for key, renamed in summary_fields.items():
                    match = re.search(r"(?<![A-Za-z0-9_])" + key + r"\s+(\d+)(?!\d)", line)
                    if match:
                        count_values[renamed] = int(match.group(1))
                if "seen_by_stream" in count_values and "decoded_lines" in count_values:
                    counts = count_values
            # The installed helper prints at most two diagnostic entry
            # headers. Capture only type and the non-secret path offset.
            m = re.search(r"oslog entry type ([0-9a-fA-F]+) pid \d+ path@(\d+)", line)
            if m and len(entry_header_samples) < 2:
                entry_header_samples.append({"type_hex": m.group(1),
                                             "path_offset": int(m.group(2))})
            continue
        # Keep only events whose process labels match our fixed whitelist.
        proc = re.search(r"\bprocess=([A-Za-z0-9._-]+)\[\d+\]", line)
        name = proc.group(1) if proc else "unknown"
        if name not in WHITELIST:
            continue
        lines += 1
        by_process[name] += 1
        # All content after category is examined only transiently.
        body = line.split(": ", 1)[-1]
        for category, expr in CATEGORIES.items():
            if expr.search(body):
                by_kind[category] += 1
        for code in ERROR_CODES:
            if re.search(r"(?<!\d)" + re.escape(code) + r"(?!\d)", body):
                by_code[code] += 1
    first_group = activity_control.get("group_a1", set())
    second_group = activity_control.get("group_b", set())
    qualified_activity = (
        activity_control.get("outside") == {"none"}
        and len(first_group) == len(second_group) == 1
        and first_group == activity_control.get("group_a2")
        and first_group != second_group
        and not {"none", "unavailable"} & (first_group | second_group)
    )
    child_group = activity_control.get("child_a", set())
    parent_qualified = (
        qualified_activity
        and len(child_group) == 1
        and not child_group & (first_group | second_group | {"none", "unavailable"})
        and activity_control_parents.get("child_a") == first_group
        and all(activity_control_parents.get(marker) == {"none"} for marker in ("outside", "group_a1", "group_b"))
    )
    return {
        "query_ok": stream_error is None and bool(
            counts is not None or lines or native_stages or native_errors or store_stages or
            catalog_transport or catalog_statuses),
        "stream_error": stream_error,
        "entry_header_samples": entry_header_samples,
        "native_snapshot": native_snapshot,
        "filtered_event_lines": lines,
        "process_event_counts": dict(by_process),
        "category_counts": dict(by_kind),
        "code_mentions_unverified": dict(by_code),
        "native_stage_counts": dict(native_stages),
        "native_stage_counts_by_process": {name: dict(counter) for name, counter in native_process_stages.items()},
        "native_stage_statuses": {name: dict(counter) for name, counter in native_statuses.items()},
        "native_error_codes": {name: dict(counter) for name, counter in native_errors.items()},
        "store_stage_counts": {name: dict(counter) for name, counter in store_stages.items()},
        "catalog_transport_counts": {name: dict(counter) for name, counter in catalog_transport.items()},
        "catalog_transport_tasks": {
            process: summarize_transport_tasks(tasks) for process, tasks in catalog_tasks.items()
        },
        "catalog_error_timeline": catalog_error_timeline(
            catalog_tasks, catalog_task_times, catalog_stage_times, catalog_task_groups, first_failure_groups, endpoint_groups),
        "catalog_401_timing": {
            process: summarize_401_timing(catalog_tasks[process], tasks, catalog_stage_times.get(process, {}))
            for process, tasks in catalog_task_times.items()
        },
        "catalog_activity_control": {
            "markers": len(activity_control), "qualified": qualified_activity, "parent_qualified": parent_qualified,
        },
        "catalog_401_activity": {
            process: summarize_401_activity(tasks, catalog_task_groups.get(process, {}), catalog_failure_groups.get(process, {}))
            for process, tasks in catalog_tasks.items()
        },
        "catalog_status_counts": {
            process: {service: dict(counts) for service, counts in services.items()}
            for process, services in catalog_statuses.items()
        },
        "catalog_route_counts": {
            process: {
                service: {route: dict(counts) for route, counts in routes.items()}
                for service, routes in services.items()
            }
            for process, services in catalog_routes.items()
        },
        "catalog_endpoint_counts": {
            process: {
                service: {endpoint: dict(counts) for endpoint, counts in endpoints.items()}
                for service, endpoints in services.items()
            }
            for process, services in catalog_endpoints.items()
        },
        "catalog_public_bag_matches": catalog_bag_matches,
        "catalog_endpoint_forms": {
            process: {code: [{"endpoint": literal, "peer": peer, "punctuation_candidate": candidate}
                             for literal, peer, candidate in sorted(forms)]
                      for code, forms in codes.items()}
            for process, codes in endpoint_forms.items()
        },
        "stream_counters": counts,
        "raw_messages_exported": False,
        "interpretation": "Counts of matching log lines, not completed XPC or HTTP transactions",
    }


def clock_is_valid(host):
    meta, _ = stack.query("alive amsaccountsd", host, timeout=25)
    seconds = (meta.get("clock") or {}).get("unix_seconds_rounded")
    if seconds is None:
        return False
    return abs(seconds - time.time()) < 600


def public_bag_status(host):
    _, text = stack.query("https https://bag.itunes.apple.com/bag.xml", host, timeout=18)
    match = re.search(r"https https://bag\.itunes\.apple\.com/bag\.xml: HTTP (\d{3})\b", text)
    return int(match[1]) if match else None


def springboard_readiness(response):
    """A completed helper command can still report a SpringBoard timeout."""
    matches = re.findall(
        r"\bwaitready -> locked ([01]) after [0-9]+ s( \(SpringBoard does not answer\))?\s*$",
        response or "", re.M)
    if len(matches) != 1:
        return "unavailable"
    locked, timeout = matches[0]
    if timeout:
        return "unresponsive"
    return "locked" if locked == "1" else "unlocked"


def compare_catalog_build(response, reference):
    """Keep only comparisons against a local, stock iPadOS build."""
    items = ("appstore_binary", "appstore_info", "appstore_resources",
             "music_binary", "music_info", "music_resources", "cache_index", "cache_uuid_sha256")
    if set(reference) != set(items) or not all(
            isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
            for value in reference.values()):
        raise ValueError("Incomplete or invalid stock catalog reference")
    result = dict.fromkeys(items, "unavailable")
    seen = set()
    for line in (response or "").splitlines():
        match = re.fullmatch(
            r"X910HELPER \d+\.\d+ catalog_build item=([a-z0-9_]+) sha256=([a-f0-9]{64}|unavailable)", line)
        if not match or match[1] not in result:
            continue
        key, value = match.groups()
        if key in seen:
            result[key] = "ambiguous"
        elif value != "unavailable":
            result[key] = "match" if value == reference[key] else "mismatch"
        seen.add(key)
    return result


def storekit_storefront(host):
    _, text = stack.query("storefront-start", host, timeout=15)
    if "storefront_probe started" not in text:
        return "probe_unavailable"
    state = "pending"
    for _ in range(5):
        time.sleep(2)
        _, text = stack.query("storefront-state", host, timeout=15)
        match = re.search(r"\bstorefront_probe state=([a-z_]+)$", text, re.M)
        if match and match[1] in STORE_PROBE_STATES:
            state = match[1]
            if state != "pending":
                break
    return state


def media_profile_regions(host):
    """Read the fixed storefront labels without saving any raw bag values."""
    regions = {}
    for profile in ("AppStore", "Music"):
        _, response = stack.query(f"{profile.lower()}-region-start", host, timeout=10)
        if f"amsbag started profile={profile} version=1 key=store_region" not in response:
            regions[profile] = "probe_unavailable"
            continue
        regions[profile] = "pending"
        for _ in range(5):
            time.sleep(1)
            _, response = stack.query("amsbag-state", host, timeout=10)
            if not re.search(r"\bamsbag phase=\w+ active=0\b", response):
                continue
            label = re.search(r"\bamsbag store_region=(es|us|other)$", response, re.M)
            if label and re.search(r"\bvalue=1 error=0 domain=none code=0$", response, re.M):
                regions[profile] = label[1]
            elif re.search(r"\bvalue=0 error=1 domain=AMSErrorDomain code=204$", response, re.M):
                regions[profile] = "key_missing"
            else:
                regions[profile] = "unavailable"
            break
    return regions


def permitted_boot(adb):
    if not adb or base.adb_state(adb) != "recovery":
        return {"ok": False, "reason": "no_single_recovery"}
    if base.other_round_active():
        return {"ok": False, "reason": "other_round_active"}
    local = base.local_matches()
    twrp = base.twrp_report(adb)
    approved = (base.P / "use28k/APPROVED").is_file()
    disk = shutil.disk_usage(str(base.HOME)).free
    ok = (approved and all(local.values()) and twrp.get("esp_all_match") and
          twrp.get("version") and int(twrp.get("battery") or 0) >= 20
          and disk >= 5_000_000_000 and base.REMOTE.is_file() and
          (base.HOME / "x910-work/remote-token").is_file())
    return {
        "ok": bool(ok),
        "approved": approved,
        "local_hashes_match": bool(all(local.values())),
        "esp_hashes_match": bool(twrp.get("esp_all_match")),
        "battery_percent": int(twrp.get("battery") or 0),
        "disk_gb": round(disk / 1e9, 1),
    }


def app_probe(host, bundle, name, output):
    # Open a fixed, public catalog item from the original app without signing in.
    process, catalog_url = CATALOG_ITEMS[name]
    ret = {"observed_utc": now()}
    meta, _ = stack.query("homebutton", host)
    ret["home_command_ok"] = meta["ok"]
    trace = "storetrace" if name == "appstore" else "musictrace"
    _, text = stack.query(f"{trace}-start 45", host)
    native_capture = f"{trace} started" in text
    meta, text = stack.query("open-fbs " + bundle, host, timeout=35)
    ret["open_command_ok"] = meta["ok"]
    ret["app_open_accepted"] = bool(re.search(r"open-fbs " + re.escape(bundle) + r" -> ok$", text, re.M))
    time.sleep(6)
    base.photo(name + "-feed", output)
    if not native_capture:
        _, text = stack.query(f"amsapp-start {process} 20", host)
        native_capture = f"amsapp started target={process}" in text
    _, text = stack.query("open-url " + catalog_url, host)
    ret["catalog_item_open_accepted"] = bool(re.search(r"open-url .* -> 1$", text, re.M))
    if native_capture:
        time.sleep(16)
        ok, _, text = base.remote_call("amsdiag-stop", host=host, timeout=25)
    else:
        query = "oslog 18 Music,AppStore,amsaccountsd,appstored,itunesstored 180 180"
        ok, _, text = base.remote_call(query, host=host, timeout=48)
    ret["oslog"] = sanitized_oslog(text)
    ret["oslog"]["transport_ok"] = ok
    time.sleep(4)
    base.photo(name + "-after-logs", output)
    ret["processes"] = stack.processes(
        host, [process, "amsaccountsd", "appstored", "itunesstored", "fairplayd.A2"])
    return ret


def try_rescue(host):
    """Use documented independent rescue listener only if main helper is lost."""
    if not host or not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
        return "not_available"
    script = Path(__file__).resolve().parents[1] / "rounds/x910_rescue.py"
    if not script.is_file():
        return "script_unavailable"
    try:
        p = subprocess.run(["/usr/bin/python3", str(script), host],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=20, check=False)
        return "acknowledged" if p.returncode == 0 else "failed"
    except (OSError, subprocess.TimeoutExpired):
        return "failed"


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out

    report = {
        "schema": 1,
        "mode": "signed_out_ams_lifecycle",
        "created_utc": now(),
        "status": "initializing",
        "boot_attempted": False,
        "tablet_partition_writes": False,
        "apple_credentials_used": False,
        "photos": {},
        "checks": {},
    }
    adb = base.adb()
    host = None

    def stage(value):
        report["status"] = value
        print("AMS diagnostic:", value, flush=True)

    try:
        report["checks"]["preflight"] = permitted_boot(adb)
        if not report["checks"]["preflight"]["ok"]:
            stage("ABORT_preflight")
            return
        base.photo("twrp-before", report)
        stage("verified_use28")
        p = base.run([adb, "reboot"], timeout=20)
        if p is None or p.returncode:
            stage("ABORT_reboot")
            return
        report["boot_attempted"] = True
        stage("boot_requested")

        for _ in range(23):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=22)
            if ok:
                host = ip
                break
        if host is None:
            stage("NO_authenticated_helper")
            return
        stage("helper_authenticated")
        meta, reply = stack.query("waitready 90", host, timeout=113)
        report["checks"]["waitready_command_ok"] = meta["ok"]
        readiness = springboard_readiness(reply) if meta["ok"] else "unavailable"
        report["checks"]["springboard_readiness"] = readiness
        if readiness in ("unresponsive", "unavailable"):
            stage("ABORT_springboard_" + readiness)
            return

        # Observe wall-clock restoration, do not force-set the device time.
        valid = False
        for _ in range(11):
            valid = clock_is_valid(host)
            if valid:
                break
            time.sleep(10)
        report["checks"]["clock_valid_before_apps"] = valid
        if not valid:
            stage("ABORT_clock_unsynchronized")
            return

        # A synchronized clock and a live LAN helper do not establish public reachability.
        bag_results = []
        for attempt in range(7):
            if attempt:
                time.sleep(8)
            bag_results.append(public_bag_status(host))
            if bag_results[-1] == 200:
                break
        report["checks"]["public_bag_http_statuses"] = bag_results
        if bag_results[-1] != 200:
            stage("ABORT_public_bag_unreachable")
            return

        report["checks"]["storekit_storefront"] = storekit_storefront(host)
        report["checks"]["profile_regions_before"] = media_profile_regions(host)

        report["checks"]["start_processes"] = stack.processes(
            host, ["fairplayd.A2", "amsaccountsd", "itunesstored",
                   "appstored", "Music", "AppStore"])
        report["checks"]["services"] = stack.service_checks(host)
        stage("capturing_public_storefront")
        report["checks"]["appstore"] = app_probe(
            host, "com.apple.AppStore", "appstore", report)
        stage("capturing_public_music")
        report["checks"]["music"] = app_probe(
            host, "com.apple.Music", "music", report)
        report["checks"]["end_processes"] = stack.processes(
            host, ["fairplayd.A2", "amsaccountsd", "itunesstored",
                   "appstored", "Music", "AppStore"])
        report["checks"]["public_bag_http_status_after_apps"] = public_bag_status(host)
        report["checks"]["storekit_storefront_after"] = storekit_storefront(host)
        report["checks"]["profile_regions_after"] = media_profile_regions(host)
        stage("captured")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if report["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                report["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=28)
                    report["reboot_requested"] = ok
                    if not ok:
                        report["rescue_listener"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(adb, seconds=250)
            if not report["recovery_verified"]:
                print("WARNING: recovery was NOT verified; inspect device before new round", flush=True)
        (args.out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("AMS diagnostic: report_saved", flush=True)


if __name__ == "__main__":
    main()
