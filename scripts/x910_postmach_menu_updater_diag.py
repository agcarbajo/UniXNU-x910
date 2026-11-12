#!/usr/bin/env python3
"""Read-only diagnosis of why update_ufs_config.py cannot restore X910 menu.

Does not flash, boot, mount ESP writable or call updater. Tests the legacy
transport syntax in TWRP using RAM-only files and a read-only ESP mount.
Exports only allowlisted status booleans and error classes, never raw logs,
serial numbers or hashes.
"""
import argparse
from datetime import datetime, timezone
import json
import re
import subprocess
from pathlib import Path

from x910_services_preflight import adb_path, recovery_details
from x910_services_live import HOME, P, IPAD_ROOT, EXPECTED, local_matches, sha
from x910_menu_only_use28_restore import (
    UPDATER, TEST_MENU, approved_menu, adb_single_serial, safe_recovery_gate
)

LOG=P/"rounds/round-fpmach-43323548321-1.log"
REMOTE=IPAD_ROOT/"tools/x910_remote_adb.py"
TMP="/tmp/x910-diag-menu-only.toml"

ERROR_PATTERNS={
    "mount_error":r"(?i)mount:.*(?:failed|busy|denied|not mounted|read-only)",
    "old_menu_unknown":r"(?i)unknown installed menu",
    "access_denied":r"(?i)permission denied|operation not permitted",
    "missing_path":r"(?i)no such file or directory",
    "adb_error":r"(?i)adb:.*(?:error|failed|unauthorized|offline)",
    "python_import_error":r"(?i)ModuleNotFoundError|ImportError",
    "runtime_error":r"(?i)RuntimeError",
    "success_marker":r"(?i)menu replaced",
    "restore_done_marker":r"RESTORE-DONE",
}

def classify(text):
    return {k:len(re.findall(v,text or "")) for k,v in ERROR_PATTERNS.items()}


def adb_exec(adb,serial,arguments,input_bytes=None,timeout=38):
    try:
        return subprocess.run([adb,"-s",serial,*arguments],
                              input=input_bytes,capture_output=True,
                              timeout=timeout,check=False)
    except (OSError,subprocess.TimeoutExpired):
        return None


def probe(adb,serial):
    info={}
    p=adb_exec(adb,serial,["shell","-T","sh"],b'printf "X910_DIAG_TRANSPORT_OK\n"')
    info["legacy_shell_T_supported"]=bool(p and p.returncode==0 and
                                          b"X910_DIAG_TRANSPORT_OK" in p.stdout)
    if p:
        info["legacy_shell_error_classes"]=classify(
            p.stderr.decode(errors="replace"))
    # Use a RAM-only transport copy, never touch persistent partitions.
    p=adb_exec(adb,serial,["push",str(TEST_MENU),TMP],timeout=50)
    info["adb_push_to_twrp_ram"]=bool(p and p.returncode==0)
    if info["adb_push_to_twrp_ram"]:
        p=adb_exec(adb,serial,["shell","sha256sum",TMP])
        info["twrp_ram_copy_matches_test_menu"]=bool(p and p.returncode==0 and
           p.stdout.decode(errors="replace").split()[0]==sha(TEST_MENU))
    else:
        info["twrp_ram_copy_matches_test_menu"]=False
    adb_exec(adb,serial,["shell","rm","-f",TMP],timeout=15)
    script=b'''set -eu
D=/tmp/x910-diag-ufs-ro
mkdir -p "$D"
mount -t vfat -o ro /dev/block/sda36 "$D"
trap 'umount "$D" >/dev/null 2>&1 || true' EXIT
sha256sum "$D/EFI/UniXNU/unixnu.toml"
'''
    p=adb_exec(adb,serial,["shell","-T","sh"],script,timeout=100)
    txt=(p.stdout+b"\n"+p.stderr).decode(errors="replace") if p else ""
    info["legacy_shell_readonly_mount_ok"]=bool(
        p and p.returncode==0 and
        re.search(r"(?m)^[a-f0-9]{64}\s",txt))
    info["readonly_mount_error_classes"]=classify(txt)
    return info


def static_checks():
    data={"updater_present":UPDATER.is_file() and not UPDATER.is_symlink(),
          "remote_adb_module_present":REMOTE.is_file() and not REMOTE.is_symlink()}
    if data["updater_present"] and UPDATER.stat().st_size<64*1024:
        s=UPDATER.read_text(errors="replace")
        data["updater_has_expect_guard"]="known = set(sys.argv[1:])" in s
        data["updater_mounts_rw"]="mount -t vfat /dev/block/sda36" in s
        data["updater_mounts_readonly"]="mount -t vfat -o ro /dev/block/sda36" in s
        data["updater_copies_single_menu"]="cp /tmp/x910-ufs-cfg.toml" in s
    if LOG.is_file() and not LOG.is_symlink() and LOG.stat().st_size<=2*1024**2:
        data["round_log_pattern_counts"]=classify(LOG.read_text(errors="replace"))
    return data


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report={"schema":1,"utc":datetime.now(timezone.utc).isoformat(),
            "mode":"read_only_menu_updater_environment",
            "device_files_written":False,"esp_write_attempted":False}
    try:
        report["static"]=static_checks()
        adb=adb_path()
        data=recovery_details(adb) if adb else {"state":"no_adb"}
        test_sha=sha(TEST_MENU) if TEST_MENU.is_file() and not TEST_MENU.is_symlink() else None
        report["device_gate"]=safe_recovery_gate(data,local_matches(),test_sha)
        report["approved_menu_source_verified"]=bool(approved_menu())
        serial=adb_single_serial(adb) if adb else None
        if serial and report["device_gate"]["menu_only_swap_safe"]:
            report["transport"]=probe(adb,serial)
            report["status"]="READ_ONLY_DIAGNOSTIC_COMPLETE"
        else:
            report["status"]="STOP_DEVICE_STATE_NOT_EXPECTED"
    except Exception as e:
        report["status"]="ERROR_"+type(e).__name__
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("X910 updater read-only diagnosis:",report["status"])
    if report["status"]!="READ_ONLY_DIAGNOSTIC_COMPLETE":
        raise SystemExit(4)

if __name__=="__main__":
    main()
