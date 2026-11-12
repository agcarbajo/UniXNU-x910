#!/usr/bin/env python3
"""Post-Mach experiment read-only five-hash audit in the actual TWRP ESP.

Uses already-reviewed preflight's read-only TWRP mount, compares to exact
approved use28 SHA256. Never exposes raw device hashes or serial numbers,
never writes partitions, triggers a boot, or attempts recovery itself.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from x910_services_preflight import adb_path, recovery_details
from x910_services_live import EXPECTED, local_matches

MAP = {
    "kernel": "kernel-ipados27.macho",
    "adt": "kernel-ipados27.macho.adt",
    "menu": "unixnu.toml",
    "addon": "kernel-ipados27.macho.gpuaddon",
    "trust": "kernel-ipados27.macho.trustcache",
}

def assess(device, local):
    result = {
        "status": "ABORT_UNVERIFIED",
        "tablet_modified": False,
        "twrp": device.get("state") == "recovery",
        "esp_readonly_probe": device.get("esp_probe"),
        "esp": {},
        "local": {key: bool(local.get(key)) for key in MAP},
    }
    got=device.get("esp_hashes")
    if result["twrp"] and device.get("esp_probe")=="ok" and isinstance(got, dict):
        for key, filename in MAP.items():
            value=got.get(filename)
            if value=="MISSING":
                state="missing"
            elif isinstance(value,str) and len(value)==64:
                state="approved" if value == EXPECTED[key] else "DIFFERS"
            else:
                state="unavailable"
            result["esp"][key]=state
    else:
        for key in MAP: result["esp"][key]="unverified"
    result["approved_count"]=sum(x=="approved" for x in result["esp"].values())
    result["different_count"]=sum(x=="DIFFERS" for x in result["esp"].values())
    result["missing_count"]=sum(x=="missing" for x in result["esp"].values())
    result["exact_use28_restored"]=(
        result["twrp"] and result["approved_count"]==5 and
        all(result["local"].values()))
    result["status"]=(
        "VERIFIED_USE28_RECOVERED" if result["exact_use28_restored"] else
        "ABORT_LOCAL_REFERENCE_CHANGED" if not all(result["local"].values()) else
        "ESP_DIFFERS_NO_WRITES" if result["different_count"] or result["missing_count"] else
        "ESP_HASHES_UNAVAILABLE")
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    adb=adb_path()
    device=recovery_details(adb) if adb else {"state":"no_adb"}
    data=assess(device, local_matches())
    data["utc"]=datetime.now(timezone.utc).isoformat()
    data["one_recovery_device"]=device.get("connected_count")==1
    data["camera_not_required"]=True
    (args.out/"report.json").write_text(json.dumps(data,indent=2)+"\n")
    print("X910 exact ESP verification:",data["status"],flush=True)
    if not data["exact_use28_restored"]:
        raise SystemExit(4)

if __name__=="__main__":
    main()
