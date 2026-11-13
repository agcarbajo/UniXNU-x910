#!/usr/bin/env python3
"""Read-only Mac qualification gate before a single diagnostic test boot.

No device contact or file writes outside an optional report. Uses only the
original approved use28 plus one verified own-helper candidate. The actual
device round is a separate owner-gated workflow, never triggered here.
"""
import argparse
from pathlib import Path
import json
import re
import shutil
import tomllib
from x910_services_live import P, IPAD_ROOT, HOME, EXPECTED, local_matches, sha

CANDIDATE=P/"machprobe-43317481234-1"
APPROVED_ADDON="fb867b829e6cd6c2bb3255a82ded1c4950660286f5d3552007ae85453a5228f4"
APPROVED_TRUST="707d5f3713fdd5c8ff63c2e522b056e95ba7d7706dd8d5a66438c8036f9d53f6"
CAND_ADDON="f78f07a1a426be6e1198edcb26b8f1a0ba775adaa5c0d00579466058c5095ad1"
CAND_TRUST="2bea08425c473ae3e6a36ea1afc2d715fffbaf9cab5e3d4ed7fde353ad3f572a"
MENU_NAME="x910-ufs-root-v187-ipados27-use27test.toml"

def input_ok(path, digest):
    return path.is_file() and not path.is_symlink() and sha(path)==digest

def loader_arguments_fit(text):
    """Match DarwinBoot's CHAR8 CommandLine[1024], before any ESP writes."""
    try:
        entries=tomllib.loads(text).get('entry',[])
        if not entries:return False
        for entry in entries:
            args=entry.get('args','')
            if not isinstance(args,str) or '\0' in args:return False
            if len(args.encode('ascii'))>1023:return False
        return True
    except (ValueError,TypeError,UnicodeEncodeError):
        return False

def menu_is_test_safeguarded(path):
    if not path.is_file() or path.is_symlink() or not 0<path.stat().st_size<64*1024:
        return False
    data=path.read_text(errors="replace")
    return (loader_arguments_fit(data) and "x910-wdt-ping=720" in data and
            "ipados27-test" in data and
            not re.search(r"\bx910-wdt-ping=(?:0|14400)\b|\bx910-wdt-disable=1\b",data))

def preflight():
    menu_roots=(IPAD_ROOT/"config", HOME/"x910-work/ipados/config")
    menus=[directory/MENU_NAME for directory in menu_roots]
    menu=next((p for p in menus if menu_is_test_safeguarded(p)),
              next((p for p in menus if p.is_file() and not p.is_symlink()),menus[0]))
    adt_candidates=(
        P/"bl13id/kernel.macho.adt",
        HOME/"x910-build/27/x910-payload-bl13id/kernel.macho.adt",
    )
    adt=[p for p in adt_candidates if p.is_file() and not p.is_symlink()]
    data={
        "status":"ABORT",
        "tablet_contacted":False,"partitions_written":False,
        "approved_marker":(P/"use28k/APPROVED").is_file(),
        "approved_local_hashes":all(local_matches().values()),
        "original_addon_verified":input_ok(P/"iris10a/kernel.macho.gpuaddon",APPROVED_ADDON),
        "original_trustcache_verified":input_ok(P/"iris10a/kernel.macho.trustcache",APPROVED_TRUST),
        "candidate_addon_verified":input_ok(CANDIDATE/"kernel.macho.gpuaddon",CAND_ADDON),
        "candidate_trustcache_verified":input_ok(CANDIDATE/"kernel.macho.trustcache",CAND_TRUST),
        "watchdog_720_test_menu":menu_is_test_safeguarded(menu),
        "round_sh_present":(P/"rounds/round.sh").is_file(),
        "restorer_present":(P/"rounds/restore-use2.sh").is_file(),
        "safe_adt_candidate_present":bool(adt),
        "host_free_gb":round(shutil.disk_usage(HOME).free/1e9,1),
    }
    data["test_menu_sources"]=[
        {"present":p.is_file() and not p.is_symlink(),
         "watchdog_720_safeguarded":menu_is_test_safeguarded(p)}
        for p in menus]
    data["adt_contains_local_synthetic_identifier"]=False
    for candidate in adt:
        if candidate.stat().st_size>32*1024*1024:
            continue
        raw=candidate.read_bytes()
        if b"X910-LOCAL" in raw or "X910-LOCAL".encode("utf-16le") in raw:
            data["adt_contains_local_synthetic_identifier"]=True
            break
    data["test_menu_path_present"]=menu.is_file() and not menu.is_symlink()
    if data["test_menu_path_present"] and menu.stat().st_size<64*1024:
        menu_text=menu.read_text(errors="replace")
        data["test_menu_ipados27_test_id_present"]="ipados27-test" in menu_text
        data["test_menu_watchdog_values"]=sorted({
            int(n) for n in re.findall(r"x910-wdt-ping\\s*=\\s*(\\d{1,5})",menu_text)
        })[:8]
        data["test_menu_watchdog_disabled_phrase"]=bool(re.search(
            r"\bx910-wdt-ping=(?:0|14400)\b|\bx910-wdt-disable=1\b",menu_text))
    else:
        data["test_menu_ipados27_test_id_present"]=False
        data["test_menu_watchdog_values"]=[]
        data["test_menu_watchdog_disabled_phrase"]=False
    data["status"]="READY_OFFLINE_ONLY" if (
        all(data[k] for k in (
            "approved_marker","approved_local_hashes",
            "original_addon_verified","original_trustcache_verified",
            "candidate_addon_verified","candidate_trustcache_verified",
            "watchdog_720_test_menu","round_sh_present","restorer_present",
            "safe_adt_candidate_present","adt_contains_local_synthetic_identifier")) and data["host_free_gb"]>=10) else "ABORT"
    data["need_exact_safe_adt_identity_validation"]=not data["adt_contains_local_synthetic_identifier"]
    return data

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    r=preflight()
    (a.out/"report.json").write_text(json.dumps(r,indent=2)+"\n")
    print("X910 diagnostic boot dryrun:",r["status"],flush=True)

if __name__=="__main__":
    main()
