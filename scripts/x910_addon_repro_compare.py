#!/usr/bin/env python3
"""Compare a locally rebuilt X910 addon to the SHA-approved use28 addon.

Reads NGPUADD2 entry headers and compressed-body hashes only; does not
extract Apple executables, credentials or identifiers. Does not modify
approved files, partitions or device. Candidate generated separately.
"""
import argparse
from collections import Counter
import hashlib
import json
import mmap
from pathlib import Path
import struct

MAX_BYTES=900*1024**2
MAX_ENTRIES=16000
APPROVED_ADDON_SHA256="fb867b829e6cd6c2bb3255a82ded1c4950660286f5d3552007ae85453a5228f4"
APPROVED_TRUST_SHA256="707d5f3713fdd5c8ff63c2e522b056e95ba7d7706dd8d5a66438c8036f9d53f6"


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for buf in iter(lambda:f.read(1024**2),b""):
            h.update(buf)
    return h.hexdigest()


def entries(path):
    if not path.is_file() or path.is_symlink() or not 24<=path.stat().st_size<=MAX_BYTES:
        return None
    with path.open("rb") as f:
        with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as dat:
            if dat[:8]!=b"NGPUADD2":
                return None
            count=struct.unpack_from("<I",dat,8)[0]
            if count>MAX_ENTRIES:
                return None
            at=24
            result=[]
            for i in range(count):
                if at+24>len(dat):
                    return None
                plen,mode,size,packed=struct.unpack_from("<IIQQ",dat,at)
                at+=24
                if not 1<=plen<=4096 or at+plen>len(dat):
                    return None
                name=bytes(dat[at:at+plen-1]).decode("utf8","replace")
                at+=(plen+7)&~7
                if at+packed>len(dat):
                    return None
                hashed=hashlib.sha256(dat[at:at+packed]).hexdigest()
                at+=(packed+7)&~7
                result.append((name,mode,size,hashed))
            return result


def classify_name(name):
    if name=="wifi-bin/x910-helper":
        return "owned_helper"
    if name.endswith("launchd.plist") or name.endswith("launchd.cache"):
        return "launchd_cache"
    if name.startswith("wifi-bin/"):
        return "other_wifi_bin"
    return "other_addon_entry"


def compare(approved_addon,approved_trust,candidate_addon,candidate_trust):
    data={"status":"NOT_READY","tablet_contacted":False,"partitions_modified":False,
          "approved_addon_sha":False,"approved_trust_sha":False}
    for path,expected,key in (
        (approved_addon,APPROVED_ADDON_SHA256,"approved_addon_sha"),
        (approved_trust,APPROVED_TRUST_SHA256,"approved_trust_sha")):
        if path.is_symlink() or not path.is_file() or digest(path)!=expected:
            data["status"]="ABORT_APPROVED_HASH_DISAGREEMENT"
            return data
        data[key]=True
    if any(p.is_symlink() or not p.is_file() for p in (candidate_addon,candidate_trust)):
        data["status"]="CANDIDATE_MISSING"
        return data
    original=entries(approved_addon)
    candidate=entries(candidate_addon)
    if original is None or candidate is None:
        data["status"]="PARSE_FAILED"
        return data
    data["approved_entries"]=len(original)
    data["candidate_entries"]=len(candidate)
    changes=Counter()
    for i in range(max(len(original),len(candidate))):
        if i>=len(original) or i>=len(candidate):
            changes["extra_or_missing_entry"]+=1
            continue
        if original[i]!=candidate[i]:
            name=original[i][0]
            if name!=candidate[i][0]:
                changes["entry_order_or_name"]+=1
            else:
                changes[classify_name(name)]+=1
    data["entry_change_classes"]=dict(changes)
    data["candidate_addon_sha256"]=digest(candidate_addon)
    data["candidate_trust_sha256"]=digest(candidate_trust)
    data["same_addon"]=data["candidate_addon_sha256"]==APPROVED_ADDON_SHA256
    data["same_trustcache"]=data["candidate_trust_sha256"]==APPROVED_TRUST_SHA256
    data["status"]="COMPLETE"
    return data


def main():
    ap=argparse.ArgumentParser()
    for key in ("approved-addon","approved-trust","candidate-addon","candidate-trust","out"):
        ap.add_argument("--"+key,required=True,type=Path)
    opts=ap.parse_args()
    opts.out.mkdir(parents=True,exist_ok=True)
    report=compare(opts.approved_addon,opts.approved_trust,
                   opts.candidate_addon,opts.candidate_trust)
    (opts.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("X910 addon reproduction:",report["status"],
          report.get("entry_change_classes"),flush=True)


if __name__=="__main__":
    main()
