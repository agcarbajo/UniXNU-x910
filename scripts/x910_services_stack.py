#!/usr/bin/env python3
"""Observe the ORIGINAL Apple services on the approved use28 X910 boot.

This script has no firmware/root writes, no Apple ID login, no DRM patching,
and never exports authentication data, raw logs, device serials or keychain
values. Run exclusively with an authorized, free TWRP-connected tablet.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

import x910_services_live as base


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def single_event(output):
    """Extract only generated helper timestamps, never raw log bodies."""
    if not output:
        return None
    match = re.search(r"X910HELPER\s+(\d+(?:\.\d+)?)\s", output)
    if not match:
        return None
    seconds = float(match.group(1))
    return {"unix_seconds_rounded": round(seconds),
            "wall_clock_valid": seconds >= 1577836800}


def query(command, host, *, timeout=30):
    start = now_iso()
    ok, _, text = base.remote_call(command, host=host, timeout=timeout)
    return {"ok": ok, "host_query_utc": start, "clock": single_event(text)}, text or ""


def processes(host, terms):
    result = {}
    for name in terms:
        meta, body = query("alive " + name, host, timeout=22)
        m = re.search(r"alive\s+" + re.escape(name) + r"\s*->\s*(none|[\d,]+)", body)
        if m:
            meta["running"] = m.group(1) != "none"
        else:
            meta["running"] = None
        result[name] = meta
    return result


def service_checks(host):
    answer = {}
    meta, body = query("ioclass com_apple_driver_FairPlayIOKit", host)
    match = re.search(r"ioclass com_apple_driver_FairPlayIOKit:\s+(\d+)\s", body)
    answer["fairplay_iokit"] = {
        **meta, "service_count": int(match.group(1)) if match else None,
        "returned_kernel_error": bool(re.search(
            r"ioclass com_apple_driver_FairPlayIOKit:\s+kr 0x", body)),
    }

    meta, body = query("jobs fairplay", host)
    match = re.search(r"jobs fairplay:\s+(\d+) entries,\s+(\d+) match:", body)
    entry = re.search(r"com\.apple\.fairplayd\.A2=(true|false|0|1|YES|NO)", body, re.I)
    answer["launchd_fairplay_job"] = {
        **meta,
        "matches": int(match.group(2)) if match else None,
        "disabled_value": entry.group(1) if entry else None,
    }

    # READ of fixed PUBLIC values previously written by the port. This does
    # not enumerate user keychain entries or write anything.
    meta, body = query("kctest read", host)
    found = {}
    for cls, status in re.findall(
            r"\b(akpu|aku|cku|ak|ck):del\s+-?\d+\s+add\s+-?\d+\s+get\s+(-?\d+)", body):
        found[cls] = int(status)
    answer["fixed_test_keychain"] = {
        **meta, "status_by_class": found,
        "values_returned": False,
        "all_read_success": len(found) == 5 and all(v == 0 for v in found.values()),
    }
    return answer


def take_photo(name, report):
    base.photo(name, report)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--mode", choices=("stack", "music_lifecycle"), default="stack")
    args = ap.parse_args()
    base.OUT = args.out
    args.out.mkdir(parents=True, exist_ok=True)

    report = {
        "schema": 1, "experiment": "original-apple-services-use28-observation",
        "mode": args.mode,
        "created_utc": now_iso(), "photos": {},
        "boot_attempted": False, "tablet_partition_writes": False,
        "apple_credentials_used": False,
        "status": "not_started",
        "checks": {},
    }
    binary = base.adb()
    host = None
    returned_to_recovery = False

    def stage(name, data=None):
        report["status"] = name
        print("Apple services observe:", name, flush=True)
        if data is not None:
            report["checks"][name] = data

    try:
        if binary is None or base.adb_state(binary) != "recovery":
            stage("ABORT_no_single_TWRP_device")
            return
        if base.other_round_active():
            stage("ABORT_other_round_active")
            return
        local = base.local_matches()
        twrp = base.twrp_report(binary)
        import shutil
        free = shutil.disk_usage(str(base.HOME)).free
        ready = (
            (base.P / "use28k/APPROVED").is_file() and
            all(local.values()) and twrp.get("esp_all_match", False) and
            bool(twrp.get("version")) and
            int(twrp.get("battery") or 0) >= 20 and
            free >= 5_000_000_000
        )
        report["checks"]["preflight"] = {
            "approved_marker": (base.P / "use28k/APPROVED").is_file(),
            "local_artifacts_match": all(local.values()),
            "esp_matches": twrp.get("esp_all_match"),
            "battery_percent": twrp.get("battery"),
            "free_disk_gb": round(free / 1e9, 2),
        }
        if not ready:
            stage("ABORT_preflight_disagreement")
            return
        if not base.REMOTE.is_file() or not (base.HOME / "x910-work/remote-token").is_file():
            stage("ABORT_helper_unavailable")
            return
        stage("verified_use28_ready")
        take_photo("twrp-before", report)
        start = base.run([binary, "reboot"], timeout=25)
        if start is None or start.returncode:
            stage("ABORT_reboot_failed")
            return
        report["boot_attempted"] = True
        stage("approved_use28_boot_requested")
        for _ in range(24):
            time.sleep(12)
            ok, address, _ = base.remote_call("alive SpringBoard", timeout=20)
            if ok:
                host = address
                break
        take_photo("ios-first", report)
        if host is None:
            stage("NO_7910_helper_available")
            return
        stage("helper_authenticated")
        meta, _ = query("waitready 90", host, timeout=113)
        report["checks"]["ui_ready"] = meta
        if args.mode == "music_lifecycle":
            # Do not open the app until the observed boot-time Unix-epoch
            # clock has had an opportunity to resynchronize.
            time.sleep(70)
            report["checks"]["music_before_open"] = processes(
                host, ["Music", "musicd", "fairplayd.A2", "amsaccountsd"])
            base.remote_call("homebutton", host=host)
            for method in ("open-fbs", "open-app"):
                label = method.replace("-", "_")
                meta, _ = query(method + " com.apple.Music", host, timeout=38)
                section = {"open": meta}
                report["checks"]["music_" + label] = section
                time.sleep(8)
                take_photo("music-" + label + "-8s", report)
                section["after_8s"] = processes(
                    host, ["Music", "musicd", "fairplayd.A2",
                           "amsaccountsd", "medialibraryd"])
                time.sleep(22)
                take_photo("music-" + label + "-30s", report)
                section["after_30s"] = processes(
                    host, ["Music", "musicd", "fairplayd.A2",
                           "amsaccountsd", "medialibraryd"])
                base.remote_call("homebutton", host=host)
                time.sleep(4)
        else:
            process_names = [
                "fairplayd.A2", "adid", "amsaccountsd", "appstored",
                "itunesstored", "akd", "securityd",
                "appleaccountd", "fairplaydeviceid"
            ]
            report["checks"]["early"] = {
                "processes": processes(host, process_names),
                "services": service_checks(host),
            }
            # Allow the clock to synchronize and compare the very same services.
            time.sleep(70)
            report["checks"]["after_clock_settle"] = {
                "processes": processes(host, process_names),
                "services": service_checks(host),
            }
            base.remote_call("homebutton", host=host)
            for bundle, label in (
                ("com.apple.AppStore", "appstore"),
                ("com.apple.Music", "music"),
            ):
                meta, _ = query("open-fbs " + bundle, host, timeout=32)
                report["checks"]["app_" + label] = {"open_command": meta}
                time.sleep(28)
                take_photo(label + "-after-clock-settle", report)
                report["checks"]["app_" + label]["processes"] = processes(
                    host, ["fairplayd.A2", "amsaccountsd", "appstored", "itunesstored"])
                base.remote_call("homebutton", host=host)
        stage("observations_collected")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if report["boot_attempted"] and binary:
            if base.adb_state(binary) == "recovery":
                returned_to_recovery = True
            elif host is not None:
                ok, _, _ = base.remote_call("reboot", host=host, timeout=26)
                report["reboot_command_ok"] = ok
                returned_to_recovery = base.wait_recovery(binary, seconds=240)
            else:
                report["reboot_command_ok"] = False
                report["recovery_note"] = "Cannot command reboot without authenticated helper"
        report["recovery_verified"] = returned_to_recovery
        if returned_to_recovery:
            print("Apple services observe: recovery verified", flush=True)
        elif report["boot_attempted"]:
            print("Apple services observe: WARNING recovery unverified", flush=True)
        (args.out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("Apple services observe: report saved", flush=True)


if __name__ == "__main__":
    main()
