#!/usr/bin/env python3
"""Diagnose X910 TWRP ESP read-write mount EBUSY without any mount or write.

Only reads proc mountinfo, sysfs read-only flags, and one recovery preflight.
Exports static mount categories and booleans; no raw paths except X910 RAM
mountpoint basenames, no serial numbers or account data.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import PurePosixPath, Path
import re
import subprocess

from x910_services_preflight import adb_path, recovery_details
from x910_services_live import local_matches, sha
from x910_menu_only_use28_restore import (
    TEST_MENU, adb_single_serial, safe_recovery_gate
)


def safe_mount_category(raw):
    if raw.startswith("/tmp/x910-"):
        tail=PurePosixPath(raw).name
        return "tmp/"+tail if re.fullmatch(r"x910-[a-zA-Z0-9_.-]{1,70}",tail) else "tmp/other"
    if raw.startswith("/mnt"):
        return "/mnt"
    if raw.startswith("/esp"):
        return "/esp"
    if raw.startswith("/storage"):
        return "/storage"
    return "other"


def parse_mountinfo(raw,major_minor):
    result=[]
    if not re.fullmatch(r"[0-9]{1,4}:[0-9]{1,4}",major_minor or ""):
        return result
    for line in (raw or "").splitlines():
        fields=line.split()
        if len(fields)<10 or fields[2]!=major_minor or "-" not in fields:
            continue
        pos=fields.index("-")
        result.append({
            "target":safe_mount_category(fields[4]),
            "mount_mode":"ro" if "ro" in fields[5].split(",") else "rw",
            "fstype":fields[pos+1] if fields[pos+1] in ("vfat","msdos","exfat") else "other"
        })
    return result[:20]


def read(adb,serial,*args):
    try:
        result=subprocess.run([adb,"-s",serial,"shell",*args],
            capture_output=True,timeout=35,check=False)
    except (OSError,subprocess.TimeoutExpired):
        return None
    return result.stdout.decode(errors="replace").strip() if result.returncode==0 else None


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    report={"schema":1,"utc":datetime.now(timezone.utc).isoformat(),
            "status":"STOP","mode":"read_only_twrp_sda36_mount_state",
            "esp_write_attempted":False,"device_mount_attempted":False,
            "other_os_touched":False}
    try:
        adb=adb_path()
        pre=recovery_details(adb) if adb else {"state":"no_adb"}
        test_sha=sha(TEST_MENU) if TEST_MENU.is_file() and not TEST_MENU.is_symlink() else None
        gate=safe_recovery_gate(pre,local_matches(),test_sha)
        report["same_known_test_menu"]=gate["test_menu_hash_matches_device"]
        report["other_four_use28"]=gate["other_four_original"]
        serial=adb_single_serial(adb) if adb else None
        if not serial or not gate["menu_only_swap_safe"]:
            report["status"]="STOP_GATE_FAILED"
        else:
            major=read(adb,serial,"cat","/sys/class/block/sda36/dev")
            mi=read(adb,serial,"cat","/proc/self/mountinfo")
            report["esp_block_readonly_flag"]=read(adb,serial,"blockdev","--getro","/dev/block/sda36")
            report["esp_sysfs_ro"]=read(adb,serial,"cat","/sys/class/block/sda36/ro")
            report["parent_disk_sysfs_ro"]=read(adb,serial,"cat","/sys/class/block/sda/ro")
            report["esp_existing_mounts"]=parse_mountinfo(mi,major)
            report["esp_existing_mount_count"]=len(report["esp_existing_mounts"])
            report["status"]="READ_ONLY_INVENTORY_COMPLETE" if major and mi else "STOP_MOUNTINFO_UNAVAILABLE"
    except Exception as e:
        report["status"]="ERROR_"+type(e).__name__
    (args.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("X910 mount-busy read-only inventory:",report["status"],flush=True)
    if report["status"]!="READ_ONLY_INVENTORY_COMPLETE":
        raise SystemExit(4)

if __name__=="__main__":
    main()
