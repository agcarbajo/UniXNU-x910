#!/usr/bin/env python3
"""Read-only inventory of X910's trusted addon packer and use28 recipe.

Outputs safe Python AST/function names and JSON key shapes, not file bytes,
private identities, command contents, or raw trustcache. No device contact.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

ROOT=Path.home()/"x910-build/27/x910-payload"
PACKER=ROOT/"make-x910-wifi-addon27.py"
APPROVED=ROOT/"iris10a"
MAX_SOURCE_BYTES=5*1024**2
MAX_JSON_BYTES=2*1024**2


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packer_summary(path):
    report={"present":False}
    if not path.is_file() or path.is_symlink() or path.stat().st_size>MAX_SOURCE_BYTES:
        return report
    report["present"]=True
    src=path.read_text(errors="replace")
    report["source_sha256"]=sha(path)
    try:
        tree=ast.parse(src)
    except SyntaxError:
        return {**report,"parse":"SYNTAX_ERROR"}
    funcs=[]
    for node in ast.walk(tree):
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            continue
        lineno=node.lineno
        end=getattr(node,"end_lineno",lineno)
        body="\n".join(src.splitlines()[lineno-1:end]).lower()
        if any(term in body for term in ("trustcache","cdhash","codesign",
                                         "launchd_cache","wifi-bin")):
            funcs.append({"function":node.name if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,80}",node.name) else "other",
                          "line":lineno,
                          "mentions_trustcache":"trustcache" in body,
                          "mentions_cdhash":"cdhash" in body,
                          "mentions_wifi_bin":"wifi-bin" in body,
                          "mentions_job_environment":"job_environment" in body})
    report["parse"]="COMPLETE"
    report["relevant_functions"]=funcs[:50]
    report["trustcache_line_count"]=src.lower().count("trustcache")
    report["cdhash_line_count"]=src.lower().count("cdhash")
    return report


def json_shape(obj,depth=0):
    if depth>=3:
        return type(obj).__name__
    if isinstance(obj,dict):
        return {k:json_shape(v,depth+1) for k,v in obj.items()
                if isinstance(k,str) and len(k)<90 and
                   not re.search(r"(?i)token|secret|key|credential|serial|identifier|id$",k)}
    if isinstance(obj,list):
        return {"type":"list","count":len(obj),
                "first_item_type":type(obj[0]).__name__ if obj else "empty"}
    return type(obj).__name__


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    result={"schema":1,"created_utc":datetime.now(timezone.utc).isoformat(),
            "tablet_contacted":False,"partitions_written":False,
            "packer":packer_summary(PACKER),"approved_addon_metadata":{}}
    for name in ("wifi-addon.json","kernel.macho.trustcache","kernel.macho.gpuaddon"):
        path=APPROVED/name
        result["approved_addon_metadata"][name]={"present":path.is_file() and not path.is_symlink()}
        if name=="wifi-addon.json" and path.is_file() and not path.is_symlink() and path.stat().st_size<=MAX_JSON_BYTES:
            try:
                result["approved_addon_metadata"][name]["shape"]=json_shape(json.loads(path.read_text()))
            except (ValueError,OSError):
                result["approved_addon_metadata"][name]["shape"]="UNAVAILABLE"
    (args.out/"report.json").write_text(json.dumps(result,indent=2)+"\n")
    print("X910 packer audit:",result["packer"].get("parse","NO_SOURCE"),flush=True)


if __name__=="__main__":
    main()
