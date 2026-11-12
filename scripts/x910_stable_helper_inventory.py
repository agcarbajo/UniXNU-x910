#!/usr/bin/env python3
"""Read-only inventory of approved use28 addon-embedded UniXNU helper.

Verifies exact stable addon SHA256 before parsing NGPUADD2. Inspects only
known helper names, never writes or publishes addon contents/other filenames.
Mac local files only; no iPadOS boot, USB or changes to partitions.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import mmap
import os
from pathlib import Path
import struct
import zlib

ROOT=Path.home()/"x910-build/27/x910-payload"
APPROVED_ADDON_SHA256="fb867b829e6cd6c2bb3255a82ded1c4950660286f5d3552007ae85453a5228f4"
MAX_BYTES=900*1024**2
MAX_ENTRIES=15000
CANDIDATE_ADDONS=(
    "use28k/kernel.macho.gpuaddon",
    "iris10a/kernel.macho.gpuaddon",
)
LOCAL_HELPERS=(
    "app1-user/bin/x910-helper",
    "apps53-user/bin/x910-helper",
    "apps47-user/bin/x910-helper",
    "apps6-user/bin/x910-helper",
)


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024**2),b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_addon(path, required_sha):
    result={"present":False,"approved_sha":False,"matching_helper_entries":[]}
    if path.is_symlink() or not path.is_file():
        return result
    result["present"]=True
    if not 24<=path.stat().st_size<=MAX_BYTES:
        result["status"]="WRONG_SIZE"
        return result
    result["approved_sha"]=digest(path)==required_sha
    if not result["approved_sha"]:
        result["status"]="NOT_APPROVED_ADDON"
        return result
    with path.open("rb") as file:
        with mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as dat:
            if dat[:8]!=b"NGPUADD2":
                result["status"]="NOT_NGPUADD2"
                return result
            count=struct.unpack_from("<I",dat,8)[0]
            if count>MAX_ENTRIES:
                result["status"]="ENTRY_COUNT_LIMIT"
                return result
            pos=24
            for i in range(count):
                if pos+24>len(dat):
                    result["status"]="HEADER_TRUNCATED"
                    return result
                plen,mode,size,packed=struct.unpack_from("<IIQQ",dat,pos)
                pos+=24
                if not 1<=plen<=4096 or pos+plen>len(dat):
                    result["status"]="BAD_NAME"
                    return result
                name=bytes(dat[pos:pos+plen-1]).decode("utf8","replace")
                pos+=(plen+7)&~7
                if pos+packed>len(dat):
                    result["status"]="TRUNCATED_BODY"
                    return result
                if name.endswith("/x910-helper") and size<20*1024**2:
                    try:
                        blob=zlib.decompress(dat[pos:pos+packed])
                    except (zlib.error,ValueError):
                        blob=None
                    if blob is not None and len(blob)==size:
                        result["matching_helper_entries"].append({
                            "entry":name[:180],"mode_octal":oct(mode),
                            "bytes":size,"sha256":hashlib.sha256(blob).hexdigest(),
                        })
                pos+=(packed+7)&~7
            result["total_entries"]=count
            result["status"]="COMPLETE"
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    report={
        "schema":1,"created_utc":datetime.now(timezone.utc).isoformat(),
        "mode":"approved_addon_owned_helper_inventory",
        "tablet_contacted":False,"partitions_modified":False,
        "addons":{},"mac_staged_helpers":{},
    }
    for rel in CANDIDATE_ADDONS:
        report["addons"][rel]=inspect_addon(ROOT/rel,APPROVED_ADDON_SHA256)
    for rel in LOCAL_HELPERS:
        path=ROOT/rel
        if path.is_file() and not path.is_symlink() and 0<path.stat().st_size<20*1024**2:
            report["mac_staged_helpers"][rel]={
                "present":True,"bytes":path.stat().st_size,"sha256":digest(path)}
        else:
            report["mac_staged_helpers"][rel]={"present":False}
    (args.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("X910 stable helper inventory:",sum(len(x["matching_helper_entries"])
        for x in report["addons"].values()))


if __name__=="__main__":
    main()
