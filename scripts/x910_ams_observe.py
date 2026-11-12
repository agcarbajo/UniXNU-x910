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

def sanitized_oslog(response):
    """Parse log event lines in memory; do not return or save raw text."""
    if not response:
        return {"query_ok": False, "log_lines": 0}
    by_process = Counter()
    by_kind = Counter()
    by_code = Counter()
    counts = None
    stream_error = None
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
            if "oslog: symbols missing" in line:
                stream_error = "symbols_missing"
            elif "oslog: no stream" in line:
                stream_error = "no_stream"
            # Parse the helper's existing final report verbatim into numeric
            # counters; never retain or export raw line contents.
            if re.search(r"\boslog\s+\d+ s\s+", line) and " events " in line:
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
    return {
        "query_ok": stream_error is None,
        "stream_error": stream_error,
        "entry_header_samples": entry_header_samples,
        "filtered_event_lines": lines,
        "process_event_counts": dict(by_process),
        "category_counts": dict(by_kind),
        "code_mentions_unverified": dict(by_code),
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
    # No account, search, protected content or login interaction.
    ret = {"observed_utc": now()}
    meta, _ = stack.query("homebutton", host)
    ret["home_command_ok"] = meta["ok"]
    meta, _ = stack.query("open-fbs " + bundle, host, timeout=35)
    ret["open_command_ok"] = meta["ok"]
    time.sleep(6)
    # Existing helper's LoggingSupport SPI is used solely for observable
    # AMS/AppStore/Music network lifecycle, NOT FairPlay internals.
    query = "oslog 18 Music,AppStore,amsaccountsd,appstored,itunesstored 180 180"
    ok, _, text = base.remote_call(query, host=host, timeout=48)
    ret["oslog"] = sanitized_oslog(text)
    ret["oslog"]["transport_ok"] = ok
    time.sleep(4)
    base.photo(name + "-after-logs", output)
    ret["processes"] = stack.processes(
        host, ["Music" if name == "music" else "AppStore",
               "amsaccountsd", "appstored", "itunesstored", "fairplayd.A2"])
    return ret


def try_rescue(host):
    """Use documented independent rescue listener only if main helper is lost."""
    if not host or not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
        return "not_available"
    script = base.ROOT / "publish/UniXNU-x910/rounds/x910_rescue.py"
    if not script.is_file():
        return "script_unavailable"
    try:
        p = subprocess.run(["/usr/bin/python3", str(script), host],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=20, check=False)
        return "attempted" if p.returncode == 0 else "failed"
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
        meta, _ = stack.query("waitready 90", host, timeout=113)
        report["checks"]["waitready_command_ok"] = meta["ok"]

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
