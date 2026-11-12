#!/usr/bin/env python3
"""One controlled, signed-out Mach bootstrap service availability trial.

Uses existing UniXNU round.sh/restore-use2.sh, approved use28 kernel, the
strictly verified one-helper addon, bl13id synthetic-ID ADT and the X910
12-minute watchdog test menu. Does not call Apple FairPlay APIs or sign in.
Exports only bounded status/codes and boolean OBS results. A test is NEVER
marked successful without exact five-hash use28 restoration in TWRP.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

import x910_services_live as base
from x910_ams_observe import permitted_boot
from x910_machprobe_boot_gates import (
    preflight as local_preflight, CANDIDATE,
    CAND_ADDON, CAND_TRUST, menu_is_test_safeguarded,
)

ROOT=base.IPAD_ROOT
MENU=base.HOME/"x910-work/ipados/config/x910-ufs-root-v187-ipados27-use27test.toml"
KERNEL=base.P/"use28k/kernel.macho"
ROUNDS=base.P/"rounds"
ENDPOINTS=(
    "com.apple.xpc.amsengagementd",
    "com.apple.fairplayd",
    "com.apple.fairplayd.versioned",
    "com.apple.fairplayd.xpc",
    "com.apple.unfreed",
)
PHASES=("before", "appstore", "music")
MAX_ROUND_SECONDS=1470
EXPECTED_PREFIX=re.compile(
    r"machlookup (com\.apple\.[a-z.]+): kr 0x([0-9a-fA-F]{1,8}) present=([01])"
)

def safe_adt():
    for f in (base.P/"bl13id/kernel.macho.adt",
              base.HOME/"x910-build/27/x910-payload-bl13id/kernel.macho.adt"):
        if f.is_file() and not f.is_symlink() and 0<f.stat().st_size<32*1024*1024:
            raw=f.read_bytes()
            if b"X910-LOCAL" in raw or "X910-LOCAL".encode("utf-16le") in raw:
                return f
    return None


def one_recovery_serial(adb):
    p=base.run([adb,"devices"],timeout=18)
    if p is None or p.returncode:
        return None
    lines=[line.split() for line in p.stdout.decode(errors="replace").splitlines()[1:]]
    rows=[a for a in lines if len(a)>1 and a[1] in
          ("recovery","device","offline","unauthorized","sideload")]
    if len(rows)!=1 or rows[0][1]!="recovery":
        return None
    # Never publish the serial.
    return rows[0][0]


def extract_mach_response(raw,name):
    # No raw output is exported; absence is distinct from negative lookup.
    matches=[m for m in EXPECTED_PREFIX.finditer(raw or "") if m.group(1)==name]
    if len(matches)!=1:
        return {"response_decoded":False}
    code=int(matches[0].group(2),16)
    return {"response_decoded":True,"mach_result_hex":"0x%x"%code,
            "mach_endpoint_available":matches[0].group(3)=="1"}


def observe(host,label):
    results={}
    for name in ENDPOINTS:
        ok,_,raw=base.remote_call("machlookup "+name,host=host,timeout=23)
        results[name]={"transport_ok":ok,**extract_mach_response(raw,name)}
    for pname in ("fairplayd.A2","amsengagementd"):
        ok,_,raw=base.remote_call("alive "+pname,host=host,timeout=23)
        m=re.search(r"alive\s+"+re.escape(pname)+r"\s*->\s*(none|[\d,]+)",raw or "")
        results["process."+pname]={"query_ok":ok,
                                  "running":None if m is None else m.group(1)!="none"}
    return results


def recovery_and_five_hashes(adb):
    if base.adb_state(adb)!="recovery":
        return {"recovery":False,"esp_use28_verified":False}
    actual=base.twrp_report(adb)
    return {"recovery":True,"esp_use28_verified":bool(actual.get("esp_all_match")),
            "twrp_version_available":bool(actual.get("version"))}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--label",required=True)
    a=p.parse_args()
    if not re.fullmatch(r"fpmach-[0-9]{6,20}-[1-9][0-9]{0,2}",a.label):
        raise SystemExit("Invalid fixed runner label")
    a.out.mkdir(parents=True,exist_ok=True)
    base.OUT=a.out
    report={"schema":1,"utc":datetime.now(timezone.utc).isoformat(),
            "mode":"authorized_signed_out_allowlisted_mach_bootstrap_probe",
            "status":"START","round_started":False,"apple_credentials_used":False,
            "fairplay_license_request_sent":False,"photos":{},"phases":{},
            "recovered_to_twrp":False,"approved_five_esp_hashes_restored":False}
    proc=None
    host=None
    adb=base.adb()
    local_round=ROUNDS/("round-"+a.label+".log")
    serial=one_recovery_serial(adb) if adb else None
    try:
        report["local_dryrun"]=local_preflight()
        report["device_preflight"]=permitted_boot(adb)
        identity=safe_adt()
        expected_round_tools=all((ROOT/"tools"/name).is_file() for name in (
            "update_x910_esp_file.py","update_ufs_config.py",
            "run_x910_timed_boot27.py"))
        report["original_round_tools_present"]=expected_round_tools
        if (report["local_dryrun"].get("status")!="READY_OFFLINE_ONLY" or
            not expected_round_tools or
            not report["device_preflight"].get("ok") or
            not serial or not identity or not menu_is_test_safeguarded(MENU)):
            report["status"]="ABORT_PREFLIGHT"
            return
        if base.sha(CANDIDATE/"kernel.macho.gpuaddon")!=CAND_ADDON or (
           base.sha(CANDIDATE/"kernel.macho.trustcache")!=CAND_TRUST):
            report["status"]="ABORT_CANDIDATE_HASH";return
        if local_round.exists() or (base.P/(a.label+"k")).exists():
            report["status"]="ABORT_LABEL_COLLISION";return
        env=os.environ.copy()
        env.update({"X910_ROOT":str(ROOT),"X910_ADB_SERIAL":serial,
                    "PROBE_EXTRA":"--no-bars","SCAN":"0","SCRUB":"0",
                    "PHOTOS_TOTAL":"7","PHOTOS_EVERY":"30"})
        # Log remains Mac-private. Never publish it as an artifact.
        start=time.monotonic()
        with local_round.open("xb") as out:
            proc=subprocess.Popen(
                ["/bin/zsh",str(ROUNDS/"round.sh"),str(KERNEL),str(MENU),
                 a.label,str(CANDIDATE),str(identity)],
                cwd=str(ROUNDS),env=env,stdout=out,stderr=subprocess.STDOUT)
        report["round_started"]=True
        report["status"]="ROUND_RUNNING"
        start=time.monotonic()
        while time.monotonic()-start<480 and proc.poll() is None:
            time.sleep(10)
            ok,ip,_=base.remote_call("alive SpringBoard",timeout=18)
            if ok:
                host=ip
                break
        if host:
            base.remote_call("waitready 90",host=host,timeout=110)
            report["phases"]["before"]=observe(host,"before")
            for phase,bundle in (("appstore","com.apple.AppStore"),
                                 ("music","com.apple.Music")):
                base.remote_call("homebutton",host=host,timeout=24)
                ok,_,_=base.remote_call("open-fbs "+bundle,host=host,timeout=36)
                report[phase+"_open_accepted"]=ok
                time.sleep(20)
                report["phases"][phase]=observe(host,phase)
                base.photo(phase+"-visible",report)
            report["status"]="PROBES_COLLECTED"
        else:
            report["status"]="NO_AUTHENTICATED_HELPER"
    except Exception as exc:
        report["status"]="ERROR_"+type(exc).__name__
    finally:
        if proc:
            if host:
                try:
                    ok,_,_=base.remote_call("reboot",host=host,timeout=24)
                    report["reboot_command_accepted"]=ok
                except Exception:
                    report["reboot_command_accepted"]=False
            remaining=max(40,MAX_ROUND_SECONDS-(time.monotonic()-start))
            try:
                report["round_return_code"]=proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                report["status"]="ROUND_TIMEOUT_UNVERIFIED"
                # Don't kill an actively restoring round or change ESP concurrently.
                report["round_process_still_running"]=proc.poll() is None
        # No restoration while round.sh remains active: avoid two writers.
        # Retry the project's existing approved restorer ONLY when TWRP and
        # the original round has fully stopped, and only if a mismatch remains.
        if (adb and report["round_started"] and proc and proc.poll() is not None
                and base.adb_state(adb)=="recovery"
                and not base.twrp_report(adb).get("esp_all_match")):
            testdir=base.P/(a.label+"k")
            original=base.P/"use28k"
            if (testdir/"kernel.macho").is_file() and (
               original/"APPROVED").is_file() and (
               base.local_matches().get("kernel")):
                try:
                    recovery=subprocess.run(
                        ["/bin/zsh",str(ROUNDS/"restore-use2.sh"),
                         str(testdir),str(MENU)],
                        cwd=str(ROOT),capture_output=True,timeout=200,
                        check=False)
                    report["recovery_retry_attempted"]=True
                    report["recovery_retry_exit_zero"]=recovery.returncode==0
                except (OSError,subprocess.TimeoutExpired):
                    report["recovery_retry_attempted"]=True
                    report["recovery_retry_exit_zero"]=False
        if adb and report["round_started"]:
            report["after"]=recovery_and_five_hashes(adb)
            report["recovered_to_twrp"]=report["after"]["recovery"]
            report["approved_five_esp_hashes_restored"]=report["after"]["esp_use28_verified"]
            if not report["recovered_to_twrp"] or not report["approved_five_esp_hashes_restored"]:
                report["status"]="STOP_RECOVERY_OR_HASH_NOT_VERIFIED"
            elif report.get("round_return_code") != 0:
                report["status"]="ROUND_NONZERO_RESTORED_USE28"
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        print("X910 Mach bootstrap diagnostic:",report["status"],
              "recovery:",report["recovered_to_twrp"],
              "use28:",report["approved_five_esp_hashes_restored"],flush=True)
        if (report["status"]!="PROBES_COLLECTED" or
            not report["recovered_to_twrp"] or
            not report["approved_five_esp_hashes_restored"] or
            report.get("round_return_code")!=0):
            raise SystemExit(4)


if __name__=="__main__":
    main()
