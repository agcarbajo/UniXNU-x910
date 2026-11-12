#!/usr/bin/env python3
"""Inspect original FairPlay launchd contract through existing authenticated helper.

Approved use28 only; never launch the daemon directly, alter launchd state,
patch DRM, change credentials or partitions. One signed-out boot and recovery.
Plists are parsed transiently and deleted; report contains only safe contract
fields and process presence, not original data or device identifiers.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

import x910_services_live as base
import x910_services_stack as stack
from x910_ams_observe import permitted_boot, try_rescue, clock_is_valid
from x910_fairplay_launchd_offline import parse_contract

DIRS = (
    "/System/Library/LaunchDaemons",
    "/System/Library/LaunchAgents",
)
FIXED = (
    "com.apple.fairplayd.A2.plist",
    "com.apple.fairplayd.plist",
    "com.apple.fairplayd.xpc.plist",
)
MAX_FILES = 12
MAX_PLIST_SIZE = 256 * 1024


def allowed_basename(name):
    return (isinstance(name, str) and len(name) <= 120 and
            bool(re.fullmatch(r"com\.apple\.[A-Za-z0-9_.-]*fairplay[A-Za-z0-9_.-]*\.plist",
                              name, re.I)) and
            name not in {".", ".."})


def parse_listing(value):
    """Only original helper's fixed directory listing grammar; no raw output."""
    found = []
    for line in (value or "").splitlines():
        m = re.fullmatch(r"\s*-\s+(\d+)\s+([A-Za-z0-9_.-]+)\s*", line)
        if m and allowed_basename(m.group(2)) and int(m.group(1)) <= MAX_PLIST_SIZE:
            found.append(m.group(2))
    return sorted(set(found))[:MAX_FILES]


def disabled_state(raw):
    """Return only verified presence of the exact fairplay job in disabled.plist."""
    value = re.search(r"\bcom\.apple\.fairplayd\.A2=(true|false|1|0|YES|NO)\b",
                      raw or "", re.I)
    if value:
        return "disabled" if value.group(1).lower() in ("true", "yes", "1") else "explicit_enabled"
    if re.search(r"\bjobs fairplay:\s+\d+ entries,\s+0 match:", raw or ""):
        return "not_in_disabled_list"
    return "unverified"


def read_contract(host, path, output):
    """Read only a vetted original .plist from one of two fixed directories."""
    name = path.rsplit("/", 1)[-1]
    directory = path.rsplit("/", 1)[0]
    if directory not in DIRS or not allowed_basename(name):
        return {"readable": False, "reason": "not_allowlisted"}
    tmp = output / "fairplay-tmp.plist"
    try:
        p = subprocess.run(["/usr/bin/python3", str(base.REMOTE), "--host", host,
                            "--out", str(tmp), "cat " + path],
                           capture_output=True, timeout=40, check=False)
        if p.returncode != 0 or not tmp.is_file() or tmp.is_symlink():
            return {"readable": False, "reason": "unavailable"}
        size = tmp.stat().st_size
        if not 0 < size <= MAX_PLIST_SIZE:
            return {"readable": False, "reason": "invalid_size"}
        raw = tmp.read_bytes()
        result = parse_contract(raw)
        return {"readable": bool(result.get("valid")), "size_bytes": size,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "contract": result}
    except (OSError, subprocess.TimeoutExpired):
        return {"readable": False, "reason": "transport_error"}
    finally:
        tmp.unlink(missing_ok=True)


LAUNCHCTL_LABELS = ("com.apple.fairplayd.A2", "com.apple.amsengagementd")
FAIRPLAY_MACH_NAMES = ("com.apple.fairplayd", "com.apple.fairplayd.xpc",
                       "com.apple.fairplayd.versioned", "com.apple.unfreed")


def parse_launchctl_status(txt):
    """Only static status fields; raw launchctl output is never exported."""
    txt = txt if isinstance(txt, str) else ""
    out = {"has_output":bool(txt.strip()),
           "access_denied":bool(re.search(r"not permitted|permission denied",txt,re.I)),
           "job_not_found":bool(re.search(r"could not find service|service not found",txt,re.I))}
    for key,pattern in (
        ("state",r"(?m)^\s*state\s*=\s*([a-zA-Z_-]{1,32})"),
        ("runs",r"(?m)^\s*runs\s*=\s*(\d{1,10})\s*$"),
        ("last_exit_code",r"(?m)^\s*last exit code\s*=\s*(-?\d{1,10})\s*$"),
    ):
        match=re.search(pattern,txt)
        if match:
            out[key]=match.group(1).lower() if key=="state" else int(match.group(1))
    out["known_fairplay_mach_names"]=[
        n for n in FAIRPLAY_MACH_NAMES if re.search(
            r"(?<![A-Za-z0-9._-])"+re.escape(n)+r"(?![A-Za-z0-9._-])",txt)]
    return out


def launchctl_probe(host,phase,label,outdir):
    assert phase in ("before","store","music") and label in LAUNCHCTL_LABELS
    short="a" if label==LAUNCHCTL_LABELS[0] else "b"
    remote="/private/var/mobile/Library/Logs/x910-lc-"+phase+"-"+short+".txt"
    local=outdir/("private-lc-"+phase+"-"+short+".tmp")
    try:
        ok,_,_=base.remote_call(
            "runbg "+remote+" /bin/launchctl print system/"+label,
            host=host,timeout=25)
        if not ok:
            return {"query_ok":False}
        time.sleep(3)
        proc=subprocess.run(
            ["/usr/bin/python3",str(base.REMOTE),"--host",host,
             "--out",str(local),"cat "+remote],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            timeout=30,check=False)
        if proc.returncode!=0 or not local.is_file() or local.is_symlink():
            return {"query_ok":False}
        if not 0<local.stat().st_size<=128*1024:
            return {"query_ok":False,"output_bounded":False}
        return {"query_ok":True,**parse_launchctl_status(local.read_text(errors="replace"))}
    except (OSError,subprocess.TimeoutExpired):
        return {"query_ok":False}
    finally:
        local.unlink(missing_ok=True)
        base.remote_call("runbg /dev/null /bin/rm -f "+remote,host=host,timeout=16)


def collect(host, report, label):
    report["snapshots"][label] = stack.processes(
        host, ["fairplayd.A2", "amsengagementd", "appstored",
               "Music", "AppStore", "medialibraryd"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    report = {
        "schema": 1, "status": "starting",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "experiment": "fairplay-launchd-original-contract-read-only",
        "boot_attempted": False, "partition_writes": False,
        "apple_credentials_used": False, "recovery_verified": False,
        "plists": {}, "directories": {}, "snapshots": {}, "photos": {},
    }
    adb, host = base.adb(), None

    def stage(label):
        report["status"] = label
        print("X910 fairplay launchd:", label, flush=True)

    try:
        report["preflight"] = permitted_boot(adb)
        if not report["preflight"].get("ok"):
            stage("ABORT_PRE_FLIGHT")
            return
        base.photo("twrp-before", report)
        start = base.run([adb, "reboot"], timeout=25)
        if start is None or start.returncode:
            stage("ABORT_REBOOT")
            return
        report["boot_attempted"] = True
        for _ in range(24):
            time.sleep(12)
            ok, address, _ = base.remote_call("alive SpringBoard", timeout=24)
            if ok:
                host = address
                break
        if host is None:
            stage("NO_AUTHENTICATED_HELPER")
            return
        base.remote_call("waitready 90", host=host, timeout=113)
        for _ in range(10):
            if clock_is_valid(host):
                break
            time.sleep(10)
        stage("READ_ONLY_SERVICE_INSPECTION")
        report["clock_valid_before_apps"] = clock_is_valid(host)
        ok, _, txt = base.remote_call("jobs fairplay", host=host, timeout=25)
        report["launchd_disabled"] = {
            "query_ok": ok, "state": disabled_state(txt)}
        ok, _, txt = base.remote_call(
            "ioclass com_apple_driver_FairPlayIOKit", host=host, timeout=25)
        m = re.search(r"ioclass com_apple_driver_FairPlayIOKit:\s+(\d+)\s", txt or "")
        report["fairplay_iokit"] = {
            "query_ok": ok, "service_count": int(m.group(1)) if m else None}
        paths = set()
        for directory in DIRS:
            ok, _, listing = base.remote_call("ls " + directory, host=host, timeout=45)
            names = parse_listing(listing) if ok else []
            report["directories"][directory] = {
                "listing_ok": ok, "matching_plists": names}
            paths.update(directory + "/" + name for name in names)
        # Include fixed paths if ls output is incomplete. No arbitrary commands.
        paths.update(DIRS[0] + "/" + name for name in FIXED)
        paths.update(DIRS[1] + "/" + name for name in FIXED)
        for path in sorted(paths)[:MAX_FILES]:
            report["plists"][path] = read_contract(host, path, args.out)
        collect(host, report, "before_apps")
        report["launchctl_before"] = {
            x: launchctl_probe(host,"before",x,args.out) for x in LAUNCHCTL_LABELS}
        base.remote_call("homebutton", host=host, timeout=25)
        ok, _, _ = base.remote_call("open-fbs com.apple.AppStore", host=host, timeout=38)
        report["opened_appstore"] = ok
        time.sleep(27)
        collect(host, report, "after_appstore")
        report["launchctl_after_appstore"] = {
            x: launchctl_probe(host,"store",x,args.out) for x in LAUNCHCTL_LABELS}
        base.photo("appstore", report)
        base.remote_call("homebutton", host=host, timeout=25)
        ok, _, _ = base.remote_call("open-fbs com.apple.Music", host=host, timeout=38)
        report["opened_music"] = ok
        time.sleep(31)
        collect(host, report, "after_music")
        report["launchctl_after_music"] = {
            x: launchctl_probe(host,"music",x,args.out) for x in LAUNCHCTL_LABELS}
        base.photo("music", report)
        stage("COMPLETE")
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
                        report["rescue_attempt"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        (args.out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("X910 fairplay launchd: TWRP verified",
              report["recovery_verified"], flush=True)


if __name__ == "__main__":
    main()
