#!/usr/bin/env python3
"""Offline inventory of ORIGINAL Apple fairplayd.A2 and its load dependencies.

Scan only four fixed owner Mac project roots, bounded by dirs/time/bytes.
Do not modify Apple binaries or inspect private key material. Reports only
Mach-O architecture and sanitized SYSTEM dependency basenames (no raw paths).
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import time

ROOTS={
    "ipsw_extract":Path("/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446"),
    "ipados_project":Path("/Volumes/DATA/Proyectos/x910/iPad OS"),
    "x910_payload":Path.home()/"x910-build/27/x910-payload",
    "ipad_work":Path.home()/"x910-work/ipados",
}
NAMES={"fairplayd.A2","com.apple.fairplayd.A2.plist"}
SKIP={".git",".venv","node_modules","DerivedData","Caches","artifacts",
      "logs","tmp","__pycache__","actions-runner"}
MAX_PER_ROOT=7000
SECONDS_PER_ROOT=24
MAX_BIN=60*1024**2
MAX_PLIST=128*1024
SAFE_LIB=re.compile(r"^[A-Za-z0-9_.+-]{1,100}(?:\.dylib)?$")

def scan(root):
    out={"root_present":root.is_dir(),"dirs_scanned":0,"hit_dir_cap":False,
         "hit_time_cap":False,"files":[]}
    if not root.is_dir() or root.is_symlink():
        return out
    start=time.monotonic()
    for folder,dirs,files in os.walk(root,followlinks=False):
        out["dirs_scanned"]+=1
        if out["dirs_scanned"]>MAX_PER_ROOT:
            out["hit_dir_cap"]=True;break
        if time.monotonic()-start>SECONDS_PER_ROOT:
            out["hit_time_cap"]=True;break
        dirs[:]=[d for d in dirs if d not in SKIP and
                 not (Path(folder)/d).is_symlink()]
        for name in NAMES.intersection(files):
            p=Path(folder)/name
            if not p.is_file() or p.is_symlink():
                continue
            size=p.stat().st_size
            if not 0<size<=(MAX_PLIST if name.endswith(".plist") else MAX_BIN):
                continue
            out["files"].append((name,p))
            if len(out["files"])>=15:
                return out
    return out

def safe_original_plist(path):
    try:
        data=plistlib.loads(path.read_bytes())
    except (OSError, ValueError,TypeError,plistlib.InvalidFileException):
        return {"plist_parse":"FAILED"}
    if not isinstance(data,dict):
        return {"plist_parse":"NOT_DICT"}
    args=data.get("ProgramArguments")
    program=args[0] if isinstance(args,list) and args and isinstance(args[0],str) else data.get("Program")
    return {"plist_parse":"OK",
            "program_basename":Path(program).name if isinstance(program,str) and
                re.fullmatch(r"[\w./+-]{1,256}",program) else "unavailable",
            "keepalive":data.get("KeepAlive") if isinstance(data.get("KeepAlive"),bool) else "conditional_or_absent",
            "registered_services":sorted(k for k in (data.get("MachServices") or {})
                if k in {"com.apple.fairplayd","com.apple.fairplayd.versioned",
                         "com.apple.fairplayd.xpc","com.apple.unfreed"})}

def safe_dylibs(path):
    try:
        result=subprocess.run(["/usr/bin/otool","-L",str(path)],check=False,
                              capture_output=True,text=True,timeout=16)
    except (OSError,subprocess.TimeoutExpired):
        return {"otool_status":"UNAVAILABLE"}
    if result.returncode:
        return {"otool_status":"REJECTED"}
    names=[]
    for line in result.stdout.splitlines()[1:120]:
        token=line.strip().split(" (compatibility",1)[0]
        if not (token.startswith("/System/Library/") or
                token.startswith("/usr/lib/")):
            continue
        lib=Path(token).name
        if SAFE_LIB.fullmatch(lib):
            names.append(lib)
    return {"otool_status":"COMPLETE",
            "import_count":len(names),
            "system_dependency_basenames":sorted(set(names))[:55]}

ALLOWED_IMPORTS=(
    "IOServiceOpen", "IOServiceClose", "IOServiceMatching",
    "IOServiceGetMatchingService", "IOServiceGetMatchingServices",
    "IORegistryEntryCreateCFProperty", "IOConnectCallMethod",
    "IOConnectCallScalarMethod", "IOConnectCallStructMethod",
    "SecItemCopyMatching", "SecItemAdd", "SecKeyCreateSignature",
    "SecAccessControlCreateWithFlags", "SecKeychainGetStatus",
    "xpc_connection_create_mach_service", "xpc_connection_send_message",
    "xpc_connection_send_message_with_reply",
    "bootstrap_look_up", "mach_msg", "mach_port_allocate",
    "CFPreferencesCopyAppValue", "MGCopyAnswer",
)


def static_import_check(path):
    """Report only audited API names; never dump symbol tables or offsets."""
    try:
        p=subprocess.run(["/usr/bin/nm","-u",str(path)],
                         check=False,capture_output=True,text=True,timeout=24)
    except (OSError,subprocess.TimeoutExpired):
        return {"nm_status":"UNAVAILABLE"}
    if p.returncode:
        return {"nm_status":"FAILED_OR_STRIPPED"}
    found=[]
    for name in ALLOWED_IMPORTS:
        if re.search(r"(?m)(?:^|\s)_"+re.escape(name)+r"(?:\s|$)",p.stdout):
            found.append(name)
    return {"nm_status":"COMPLETE","allowlisted_import_names":found,
            "other_imports_not_exported":True}


def safe_entitlements(path):
    """Parse signature entitlements locally and export ONLY coarse categories."""
    try:
        p=subprocess.run(["/usr/bin/codesign","-d","--entitlements",":-",
                          str(path)],check=False,capture_output=True,timeout=16)
    except (OSError,subprocess.TimeoutExpired):
        return {"codesign_entitlements_status":"UNAVAILABLE"}
    try:
        obj=plistlib.loads(p.stdout)
    except (ValueError,TypeError,plistlib.InvalidFileException):
        return {"codesign_entitlements_status":"NOT_DECODED"}
    if not isinstance(obj,dict):
        return {"codesign_entitlements_status":"NOT_DICT"}
    names=[k.lower() for k in obj if isinstance(k,str)]
    return {
        "codesign_entitlements_status":"DECODED",
        "entitlement_key_count":len(names),
        "fairplay_keyname_present":any("fairplay" in k for k in names),
        "iokit_keyname_present":any("iokit" in k for k in names),
        "keychain_keyname_present":any("keychain" in k for k in names),
        "sik_or_attestation_keyname_present":any(
            "attest" in k or "sik" in k for k in names),
        "entitlement_values_exported":False
    }


def inspect_executable(path):
    try:
        output=subprocess.run(["/usr/bin/file",str(path)],check=False,
                              capture_output=True,text=True,timeout=12)
        description=output.stdout.lower()
    except (OSError,subprocess.TimeoutExpired):
        description=""
    size=path.stat().st_size
    result={
        "file_size_kb_rounded":(size+1023)//1024,
        "macho_classification":"arm64e" if "arm64e" in description else
            "arm64" if "arm64" in description else
            "other_or_unknown",
        "original_binary_untouched":True,
    }
    result.update(safe_dylibs(path))
    result.update(static_import_check(path))
    result.update(safe_entitlements(path))
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    out={"schema":1,"created_utc":datetime.now(timezone.utc).isoformat(),
         "mode":"bounded_original_binary_offline_inventory",
         "tablet_contacted":False,"partition_writes":False,
         "apple_binaries_modified":False,"roots":{}}
    for key,root in ROOTS.items():
        scan_result=scan(root)
        files=scan_result.pop("files")
        scan_result["original_files"]=[]
        for name,path in files:
            summary=safe_original_plist(path) if name.endswith(".plist") else inspect_executable(path)
            summary["file_kind"]="launchd_plist" if name.endswith(".plist") else "original_fairplayd_binary"
            scan_result["original_files"].append(summary)
        out["roots"][key]=scan_result
    (args.out/"report.json").write_text(json.dumps(out,indent=2)+"\n")
    print("X910 fairplayd.A2 original offline inventory",
          sum(len(x["original_files"]) for x in out["roots"].values()),flush=True)

if __name__=="__main__":
    main()
