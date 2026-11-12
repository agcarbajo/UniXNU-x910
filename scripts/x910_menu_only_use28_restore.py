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


STALE_MOUNT="/tmp/x910-github-preflight"


def parse_sda36_mounts(text, major_minor):
    """Return exact mount points/modes only for this ESP block device."""
    if not re.fullmatch(r"\d{1,4}:\d{1,4}",major_minor or ""):
        raise RuntimeError("invalid_esp_block_identity")
    mounts=[]
    for line in (text or "").splitlines():
        parts=line.split()
        if len(parts)>9 and "-" in parts and parts[2]==major_minor:
            pos=parts.index("-")
            mounts.append({"target":parts[4],
                           "readonly":"ro" in parts[5].split(","),
                           "fstype":parts[pos+1]})
    return mounts


def clear_only_stale_preflight_ro_mount(adb,serial):
    """Unmount ONLY the verified abandoned /tmp/x910-github-preflight RO mount.

    The known temp mount is left by an earlier TWRP preflight; no other
    mountpoint can be unmounted. Never touches persistent ESP bytes.
    """
    def read(*cmd):
        p=subprocess.run([adb,"-s",serial,"shell",*cmd],
                         capture_output=True,check=False,timeout=22)
        if p.returncode:
            raise RuntimeError("mount_inventory_unavailable")
        return p.stdout.decode(errors="replace").strip()
    major=read("cat","/sys/class/block/sda36/dev")
    mounts=parse_sda36_mounts(read("cat","/proc/self/mountinfo"),major)
    if len(mounts)==0:
        return {"safe_to_mount_rw":True,"state":"already_unmounted"}
    if (len(mounts)!=1 or mounts[0]!={"target":STALE_MOUNT,
         "readonly":True,"fstype":"vfat"}):
        return {"safe_to_mount_rw":False,
                "state":"unexpected_esp_mounts_no_unmount"}
    p=subprocess.run([adb,"-s",serial,"shell","umount",STALE_MOUNT],
                     capture_output=True,timeout=35,check=False)
    if p.returncode:
        return {"safe_to_mount_rw":False,
                "state":"known_temp_ro_unmount_failed"}
    remaining=parse_sda36_mounts(read("cat","/proc/self/mountinfo"),major)
    return {"safe_to_mount_rw":not remaining,
            "state":"verified_known_temp_ro_unmounted" if not remaining
                    else "still_mounted_after_attempt"}


MENU_RAM_STAGE="/tmp/x910-use28-approved-menu-staged.toml"
WRITE_MARKERS=("X910_MOUNT_RW_OK","X910_ESP_HASHES_OK",
               "X910_STAGED_ON_ESP","X910_RENAMED_MENU","X910_VERIFIED_MENU")

def compose_restoration_shell(old_hash):
    """Only one expected menu may be overwritten, after five TWRP hash checks."""
    if not re.fullmatch(r"[a-f0-9]{64}",old_hash):
        raise ValueError("not_an_exact_sha256")
    files={
        "kernel":"X910/kernel-ipados27.macho",
        "adt":"X910/kernel-ipados27.macho.adt",
        "addon":"X910/kernel-ipados27.macho.gpuaddon",
        "trust":"X910/kernel-ipados27.macho.trustcache",
    }
    steps=[
        "set -eu",
        "D=/tmp/x910-postmach-menu-writable",
        'test -b /dev/block/sda36',
        'mkdir -p "$D"',
        'mount -t vfat -o rw /dev/block/sda36 "$D"',
        'echo X910_MOUNT_RW_OK',
        'TARGET="$D/EFI/UniXNU/unixnu.toml"',
        'STAGE="$D/EFI/UniXNU/.x910-use28-menu-stage"',
        'STAGED=0',
        """trap 'if [ "$STAGED" = 1 ]; then rm -f "$STAGE"; fi; umount "$D" >/dev/null 2>&1 || true' EXIT""",
        'test ! -e "$STAGE"',
        f'test "$(sha256sum "$TARGET" | cut -d " " -f 1)" = "{old_hash}"',
    ]
    for key,path in files.items():
        steps.append(
            f'test "$(sha256sum "$D/EFI/UniXNU/{path}" | cut -d " " -f 1)" = "{EXPECTED[key]}"')
    steps.extend([
        f'test "$(sha256sum {MENU_RAM_STAGE} | cut -d " " -f 1)" = "{EXPECTED["menu"]}"',
        "echo X910_ESP_HASHES_OK",
        f'cp {MENU_RAM_STAGE} "$STAGE"',
        'STAGED=1',
        f'test "$(sha256sum "$STAGE" | cut -d " " -f 1)" = "{EXPECTED["menu"]}"',
        'echo X910_STAGED_ON_ESP',
        'mv -f "$STAGE" "$TARGET"',
        'STAGED=0',
        'echo X910_RENAMED_MENU',
        f'test "$(sha256sum "$TARGET" | cut -d " " -f 1)" = "{EXPECTED["menu"]}"',
        'sync',
        'echo X910_VERIFIED_MENU',
    ])
    return "\n".join(steps)+"\n"


def error_category(text):
    if re.search(r"(?i)read.only file system|write.protected",text):
        return "ESP_MOUNT_READONLY"
    if re.search(r"(?i)busy|already mounted",text):
        return "ESP_MOUNT_BUSY"
    if re.search(r"(?i)permission denied|not permitted",text):
        return "PERMISSION_DENIED"
    if re.search(r"(?i)mount:",text):
        return "MOUNT_FAILED"
    if re.search(r"(?i)no space left",text):
        return "NO_SPACE"
    if re.search(r"(?i)no such file",text):
        return "PATH_MISSING"
    if re.search(r"(?i)input.output error",text):
        return "IO_ERROR"
    return "UNKNOWN_OR_FAILED_HASH_ASSERTION"


def restore_menu(adb,serial,menu,old_hash):
    """Write only unixnu.toml; report safe phases and verify through TWRP later."""
    summary={"ram_push_ok":False,"writer_exit_zero":False,
             "writer_markers":[],"failure_category":None}
    staged=subprocess.run([adb,"-s",serial,"push",str(menu),MENU_RAM_STAGE],
                          capture_output=True,check=False,timeout=45)
    if staged.returncode:
        summary["failure_category"]="RAM_STAGE_PUSH_FAILED"
        return summary
    summary["ram_push_ok"]=True
    try:
        body=compose_restoration_shell(old_hash).encode()
        p=subprocess.run([adb,"-s",serial,"shell","-T","sh"],input=body,
                         capture_output=True,check=False,timeout=170)
        out=p.stdout.decode(errors="replace")
        summary["writer_markers"]=[name for name in WRITE_MARKERS if name in out]
        summary["writer_exit_zero"]=p.returncode==0 and (
            "X910_VERIFIED_MENU" in summary["writer_markers"])
        if not summary["writer_exit_zero"]:
            summary["failure_category"]=error_category(
                (p.stdout+b"\n"+p.stderr).decode(errors="replace"))
        return summary
    finally:
        subprocess.run([adb,"-s",serial,"shell","rm","-f",MENU_RAM_STAGE],
                       capture_output=True,check=False,timeout=15)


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
        report["stale_ro_mount_release"]=clear_only_stale_preflight_ro_mount(
            adb,serial)
        if not report["stale_ro_mount_release"]["safe_to_mount_rw"]:
            report["status"]="STOP_ESP_MOUNT_NOT_EXCLUSIVE";raise EarlyStop()
        report["menu_write_attempted"]=True
        writer=restore_menu(adb,serial,menu,actual)
        report["writer_result"]=writer
        after=recovery_details(adb)
        report["post_verification"]=assess(after,local_matches())
        report["all_five_use28_verified"]=report["post_verification"]["exact_use28_restored"]
        # The preflight itself can leave this specific read-only RAM mount.
        report["stale_ro_mount_cleanup_after"]=clear_only_stale_preflight_ro_mount(
            adb,serial)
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
