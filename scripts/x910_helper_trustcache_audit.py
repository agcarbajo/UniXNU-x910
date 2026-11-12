#!/usr/bin/env python3
"""Validate original use28 trustcache and current/diagnostic helper CDHashes.

Mac-only read. The original 24A446 iPadOS Apple binaries are not touched;
no trustcache is written, no code-signing requirements are disabled.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

ROOT=Path.home()/"x910-build/27/x910-payload"
ORIGINAL=ROOT/"apps53-user/bin/x910-helper"
TRUST=ROOT/"iris10a/kernel.macho.trustcache"
ORIGINAL_SHA256="6ad6de82dd6510eb96c78e7db036df794a58bba909623444b759edeeaea6baa3"
TRUST_SHA256="707d5f3713fdd5c8ff63c2e522b056e95ba7d7706dd8d5a66438c8036f9d53f6"


def file_sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda:f.read(1024**2),b""):
            h.update(part)
    return h.hexdigest()


def codehash(binary):
    try:
        p=subprocess.run(["/usr/bin/codesign","-d","--verbose=4",str(binary)],
                         check=False,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         timeout=15,text=True)
    except (OSError,subprocess.TimeoutExpired):
        return None
    output=(p.stdout or "")+"\n"+(p.stderr or "")
    value=re.search(r"\bCDHash=([0-9a-fA-F]{40})\b",output)
    return value.group(1).lower() if value and p.returncode==0 else None


def parse_trustcache(raw):
    if len(raw)<24 or len(raw)>16*1024**2:
        return {"status":"BAD_SIZE"}
    version=struct.unpack_from("<I",raw,0)[0]
    count=struct.unpack_from("<I",raw,20)[0]
    if count>200000:
        return {"status":"BAD_COUNT"}
    item_size=22 if version in (1,2) else 20 if version==0 else None
    if item_size is None or 24+count*item_size!=len(raw):
        return {"status":"UNKNOWN_LAYOUT","version":version,"entries_count":count,
                "file_bytes":len(raw),
                "expected_bytes_20":24+count*20,
                "expected_bytes_22":24+count*22,
                "expected_bytes_24":24+count*24}
    hashes=[bytes(raw[24+i*item_size:24+i*item_size+20])
            for i in range(count)]
    return {"status":"COMPLETE","version":version,"entries_count":count,
            "entry_width":item_size,"hashes":hashes,
            "sorted_by_cdhash":hashes==sorted(hashes)}


def report(original,trust,new_helper):
    out={"status":"STARTING","tablet_contacted":False,"partitions_written":False,
         "original_sha_verified":False,"trustcache_sha_verified":False,
         "new_binary_present":False}
    for p,key,expected in ((original,"original_sha_verified",ORIGINAL_SHA256),
                           (trust,"trustcache_sha_verified",TRUST_SHA256)):
        if p.is_symlink() or not p.is_file():
            out["status"]="MISSING_APPROVED_INPUT"
            return out
        out[key]=file_sha(p)==expected
        if not out[key]:
            out["status"]="HASH_DISAGREEMENT"
            return out
    if new_helper.is_symlink() or not new_helper.is_file():
        out["status"]="NO_COMPILED_CANDIDATE"
        return out
    out["new_binary_present"]=True
    out["new_binary_sha256"]=file_sha(new_helper)
    old_cdhash=codehash(original)
    new_cdhash=codehash(new_helper)
    if not old_cdhash or not new_cdhash:
        out["status"]="CODESIGN_CDHASH_UNAVAILABLE"
        return out
    out["original_cdhash"]=old_cdhash
    out["candidate_cdhash"]=new_cdhash
    t=parse_trustcache(trust.read_bytes())
    out["trustcache_format"]=t["status"]
    if t["status"]!="COMPLETE":
        out.update({k:t[k] for k in ("version","entries_count","file_bytes",
            "expected_bytes_20","expected_bytes_22","expected_bytes_24") if k in t})
        out["status"]="CANNOT_PROVE_TRUSTCACHE_LAYOUT"
        return out
    out["version"]=t["version"]
    out["entries_count"]=t["entries_count"]
    out["sorted_by_cdhash"]=t["sorted_by_cdhash"]
    out["original_cdhash_entries"]=sum(x==bytes.fromhex(old_cdhash) for x in t["hashes"])
    out["candidate_cdhash_entries"]=sum(x==bytes.fromhex(new_cdhash) for x in t["hashes"])
    out["status"]="COMPLETE"
    return out


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--candidate",required=True,type=Path)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    data=report(ORIGINAL,TRUST,args.candidate)
    data["created_utc"]=datetime.now(timezone.utc).isoformat()
    (args.out/"report.json").write_text(json.dumps(data,indent=2)+"\n")
    print("X910 trustcache helper audit:",data["status"],
          data.get("original_cdhash_entries"),flush=True)


if __name__=="__main__":
    main()
