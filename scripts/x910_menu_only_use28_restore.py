#!/usr/bin/env python3
"""Restore ONLY original UniXNU unixnu.toml after the X910 Mach experiment.

Owner-gated, TWRP-only, expect-hash compare-and-swap.
Never writes root, Data, GPT, Android, Ubuntu, kernel, ADT, addon, trustcache.
Makes a private byte-exact Mac backup of the current ESP menu before writing.
Requires an exact match against the specific reviewed test menu, 4/5 remaining
ESP hashes matching approved use28, battery >=20%, one TWRP device, and
local SHA-verified approved original menu. Fails closed on all uncertainty.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from x910_services_preflight import adb_path, recovery_details
from x910_services_live import (
    HOME, IPAD_ROOT, P, EXPECTED, local_matches, sha
)
from x910_postmach_esp_sha_verify import assess, MAP

MENU_NAME="x910-ufs-root-v193-ipados27-use28.toml"
TEST_MENU_NAME="x910-ufs-root-v187-ipados27-use27test.toml"
TEST_MENU=HOME/"x910-work/ipados/config"/TEST_MENU_NAME
APPROVED_CANDIDATES=(
    IPAD_ROOT/"config"/MENU_NAME,
    HOME/"x910-work/ipados/config"/MENU_NAME,
)
UPDATER=IPAD_ROOT/"tools/update_ufs_config.py"
REMOTE_TMP="/tmp/x910-postmach-menu-backup.toml"

class EarlyStop(Exception):
    """Stop without a write while still producing a durable failure report."""



def approved_menu():
    return next((v for v in APPROVED_CANDIDATES
                 if v.is_file() and not v.is_symlink()
                 and sha(v)==EXPECTED["menu"]),None)


def safe_recovery_gate(device,local,test_digest):
    result=assess(device,local)
    result["test_menu_hash_matches_device"]=(
        isinstance(test_digest,str) and
        device.get("esp_hashes",{}).get(MAP["menu"])==test_digest)
    result["other_four_original"]=all(
        result["esp"].get(key)=="approved"
        for key in ("kernel","adt","addon","trust"))
    result["one_recovery_device"]=(
        device.get("state")=="recovery"
        and device.get("connected_count")==1)
    battery=device.get("battery_percent")
    result["battery_ge_20"]=bool(
        isinstance(battery,str) and battery.isdecimal()
        and int(battery)>=20)
    result["menu_only_swap_safe"]=bool(
        result["one_recovery_device"]
        and device.get("twrp_version")
        and device.get("esp_probe")=="ok"
        and result["other_four_original"]
        and result["esp"].get("menu")=="DIFFERS"
        and result["test_menu_hash_matches_device"]
        and result["battery_ge_20"]
        and all(result["local"].values()))
    return result


def adb_single_serial(adb):
    p=subprocess.run([adb,"devices"],capture_output=True,check=False,timeout=20)
    if p.returncode:
        return None
    rows=[line.split() for line in p.stdout.decode(errors="replace").splitlines()[1:]]
    rows=[x for x in rows if len(x)>=2 and x[1] in (
        "device","recovery","offline","unauthorized","sideload")]
    return rows[0][0] if len(rows)==1 and rows[0][1]=="recovery" else None


def private_backup(adb,serial,current_digest,label):
    """Read current menu from RO-mounted sda36 and persist backup on Mac."""
    script="""set -eu
D=/tmp/x910-postmach-menu-read
mkdir -p "$D"
mount -t vfat -o ro /dev/block/sda36 "$D"
trap 'umount "$D" >/dev/null 2>&1 || true' EXIT
cp "$D/EFI/UniXNU/unixnu.toml" /tmp/x910-postmach-menu-backup.toml
"""
    cmd=subprocess.run(
        [adb,"-s",serial,"shell","sh","-c",script],
        capture_output=True,timeout=90,check=False)
    if cmd.returncode:
        raise RuntimeError("read_only_mount_or_copy_failed")
    p=subprocess.run(
        [adb,"-s",serial,"exec-out","cat",REMOTE_TMP],
        capture_output=True,timeout=35,check=False)
    blob=p.stdout
    if p.returncode or not 10<len(blob)<64*1024 or (
        hashlib.sha256(blob).hexdigest()!=current_digest):
        raise RuntimeError("current_menu_backup_hash_disagreement")
    private=P/"rounds/private-recovery-backups"
    private.mkdir(mode=0o700,parents=True,exist_ok=True)
    save=private/("test-menu-before-"+label+".toml")
    fd=os.open(str(save),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    if sha(save)!=current_digest:
        raise RuntimeError("saved_backup_verification_failed")
    return True


def restore_menu(adb,serial,menu,old_hash):
    env=os.environ.copy()
    env["X910_ADB_SERIAL"]=serial
    env["X910_ADB_HOST"]="local"
    env["X910_MENU"]=str(menu)
    env["PATH"]=str(Path(adb).parent)+os.pathsep+env.get("PATH","")
    p=subprocess.run(
        ["/usr/bin/python3",str(UPDATER),old_hash],
        cwd=str(IPAD_ROOT),env=env,capture_output=True,
        check=False,timeout=180)
    # Don't expose raw updater output; the subsequent five-hash verification
    # is authoritative, and an exit code alone cannot establish restoration.
    return p.returncode==0


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--label",required=True)
    arg=ap.parse_args()
    if not re.fullmatch(r"postmach-[0-9]{6,20}-[1-9][0-9]{0,2}",arg.label):
        raise SystemExit("Invalid restoration label")
    arg.out.mkdir(parents=True,exist_ok=True)
    report={
        "schema":1,"utc":datetime.now(timezone.utc).isoformat(),
        "status":"ABORT_UNVERIFIED","mode":"menu_only_use28_restore",
        "other_partitions_written":False,"apple_account_used":False,
        "menu_write_attempted":False,"private_menu_backup_verified":False,
        "all_five_use28_verified":False,
    }
    adb=adb_path()
    serial=None
    try:
        if not adb or not UPDATER.is_file() or UPDATER.is_symlink():
            report["status"]="ABORT_REQUIRED_TOOLS_MISSING";raise EarlyStop()
        device=recovery_details(adb)
        local=local_matches()
        menu=approved_menu()
        report["approved_menu_file_verified"]=bool(menu)
        if not menu or not TEST_MENU.is_file() or TEST_MENU.is_symlink():
            report["status"]="ABORT_LOCAL_MENU_MISSING";raise EarlyStop()
        test_digest=sha(TEST_MENU)
        report["preflight"]=safe_recovery_gate(device,local,test_digest)
        if report["preflight"]["exact_use28_restored"]:
            report["status"]="VERIFIED_ALREADY_RESTORED"
            report["all_five_use28_verified"]=True
            raise EarlyStop()
        if not report["preflight"]["menu_only_swap_safe"]:
            report["status"]="ABORT_DEVICE_DIFFERENCE_OR_BATTERY";raise EarlyStop()
        serial=adb_single_serial(adb)
        if not serial:
            report["status"]="ABORT_SINGLE_TWRP_NOT_FOUND";raise EarlyStop()
        actual=device["esp_hashes"][MAP["menu"]]
        report["private_menu_backup_verified"]=private_backup(
            adb,serial,actual,arg.label)
        # Validate no one changed ESP after the read-only backup.
        fresh=recovery_details(adb)
        if not safe_recovery_gate(fresh,local_matches(),test_digest)["menu_only_swap_safe"]:
            report["status"]="ABORT_ESP_CHANGED_AFTER_BACKUP";raise EarlyStop()
        report["menu_write_attempted"]=True
        report["updater_exit_zero"]=restore_menu(adb,serial,menu,actual)
        after=recovery_details(adb)
        report["post_verification"]=assess(after,local_matches())
        report["all_five_use28_verified"]=report["post_verification"]["exact_use28_restored"]
        report["status"]=(
            "VERIFIED_USE28_RECOVERED" if report["all_five_use28_verified"] else
            "STOP_RESTORE_NOT_VERIFIED")
    except EarlyStop:
        pass
    except Exception as e:
        report["status"]="STOP_"+type(e).__name__
    finally:
        if serial and adb:
            try:
                subprocess.run([adb,"-s",serial,"shell","rm","-f",REMOTE_TMP],
                               capture_output=True,timeout=12,check=False)
            except (OSError,subprocess.TimeoutExpired):
                pass
        (arg.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        print("X910 menu-only recovery:",report["status"],
              "all_five:",report["all_five_use28_verified"],flush=True)
    if not report["all_five_use28_verified"]:
        raise SystemExit(4)


if __name__=="__main__":
    main()
