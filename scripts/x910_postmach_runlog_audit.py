#!/usr/bin/env python3
"""Offline audit of the existing X910 protected Mach trial host/kernel logs.

Reads only a FIXED, previous-run Mac path. Exports category counts and stage
order, never arbitrary log text, paths, network data, device IDs or secrets.
No tablet contact, ESP write, Apple login or DRM call.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re

HOME = Path.home()
LABEL = "fpmach-43323548321-1"
ROOT = HOME / "x910-build/27/x910-payload"
IPAD = Path("/Volumes/DATA/Proyectos/x910/iPad OS")
ROUND_LOG = ROOT / "rounds" / ("round-" + LABEL + ".log")
TEST_ROOT = ROOT / (LABEL + "k")
BOOT_LOGS = IPAD / "artifacts/ipados27-logs" / LABEL
MAX_FILE = 64 * 1024 * 1024
MAX_LINES = 250000
MAX_BOOT_DIRS = 6
MARKERS = {
    "round_finished": re.compile(r"(?<!\w)ROUND-DONE(?!\w)"),
    "restore_finished_message": re.compile(r"(?<!\w)RESTORE-DONE(?!\w)"),
    "restore_use28_invoked": re.compile(r"(?i)\brestoring use28\b"),
    "esp_read_failed": re.compile(r"\bESP-READ-FAILED\b"),
    "seal_failed": re.compile(r"\bSEAL-FAILED\b"),
    "run_adt_failed": re.compile(r"\bRUN-ADT-FAILED\b"),
    "mount_busy": re.compile(r"(?i)mount.*(?:busy|EBUSY)|ESP_MOUNT_BUSY"),
    "kernel_panic": re.compile(r"(?i)(?:kernel panic|panic(cpu|:|\s))"),
    "watchdog": re.compile(r"(?i)\b(?:watchdog|x910-wdt)\b"),
    "boot_failure": re.compile(r"(?i)(?:BOOT-FAILED|boot failed|no springboard)"),
    "helper": re.compile(r"(?i)(?:x910helper|X910HELPER|x910-helper)"),
    "fairplay": re.compile(r"(?i)fairplayd\.A2|FairPlayIOKit"),
    "ams": re.compile(r"(?i)\bamsengagementd\b|AppleMediaServices"),
    "wifi": re.compile(r"(?i)\b(?:wifi|wlan|wlp)\b"),
    "reboot": re.compile(r"(?i)\breboot\b"),
    "failed_word": re.compile(r"(?i)\b(?:failed|failure|error|timeout)\b"),
}
SOURCE_FILES = {
    "round_host": ROUND_LOG,
    "kernel_patch": TEST_ROOT / "patch.log",
    "kernel_seal": TEST_ROOT / "seal.log",
    "loader_validation": TEST_ROOT / "run_adt.log",
}
ALLOWED_BOOT_NAMES = ("latest.txt", "slots.txt")


def audit_lines(lines):
    counts = Counter()
    stages = []
    for i, line in enumerate(lines, 1):
        counts["lines_seen"] += 1
        if counts["lines_seen"] > MAX_LINES:
            counts["line_limit_hit"] += 1
            break
        if not isinstance(line, str):
            continue
        for key, pattern in MARKERS.items():
            if pattern.search(line):
                counts[key] += 1
                if key in {
                    "round_finished", "restore_finished_message",
                    "restore_use28_invoked", "esp_read_failed",
                    "seal_failed", "run_adt_failed", "mount_busy",
                    "kernel_panic", "watchdog", "boot_failure"
                } and len(stages) < 50:
                    stages.append({"line_number":i,"event":key})
    return {"counts":dict(counts),"sanitized_stage_sequence":stages}


def audit_file(file):
    if not file.is_file() or file.is_symlink():
        return {"status":"ABSENT"}
    size=file.stat().st_size
    if not 0<size<=MAX_FILE:
        return {"status":"BOUNDED_SIZE_REJECT","size_range":"invalid"}
    try:
        with file.open("r",errors="replace") as stream:
            results=audit_lines(stream)
    except OSError:
        return {"status":"READ_FAILED"}
    return {"status":"COMPLETE","file_size_bucket_mb":(size+1048575)//1048576,
            **results}


def report():
    output={"schema":1,"status":"COMPLETE",
            "captured_utc":datetime.now(timezone.utc).isoformat(),
            "mode":"single_previous_Mac_log_offline_audit",
            "tablet_contacted":False,"partition_writes":False,
            "raw_lines_exported":False,"host_logs":{},
            "kernel_logs":{}}
    for key,file in SOURCE_FILES.items():
        output["host_logs"][key]=audit_file(file)
    if BOOT_LOGS.is_dir() and not BOOT_LOGS.is_symlink():
        dirs=sorted(d for d in BOOT_LOGS.glob("untagged-*")
                    if d.is_dir() and not d.is_symlink())[:MAX_BOOT_DIRS]
        for i,d in enumerate(dirs):
            output["kernel_logs"]["capture_"+str(i)] = {
                name:audit_file(d/name) for name in ALLOWED_BOOT_NAMES}
    else:
        output["kernel_logs_status"]="NOT_PRESENT"
    output["warning"]="Pattern counts are only a host/kernel log inventory; absence of a phrase cannot establish absence of a runtime failure. All sensitive lines remain on the Mac."
    return output


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    data=report()
    (a.out/"report.json").write_text(json.dumps(data,indent=2)+"\n")
    print("X910 previous Mach log audit",
          data["host_logs"]["round_host"]["status"],
          "kernel captures",len(data["kernel_logs"]),flush=True)


if __name__=="__main__":
    main()
