#!/usr/bin/env python3
"""Read-only diagnostics for a dedicated local X910 runner.

No arbitrary user commands, no writes to tablet, no UEFI/kernel flashing.
Output stays in a short-lived private Actions artifact.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from datetime import datetime, timezone

HOME = Path.home()
PROJECT_ROOT = HOME / "x910-build/27"
CHECKED_PATHS = {
    "published_repo": PROJECT_ROOT / "publish/UniXNU-x910",
    "device_worktree": PROJECT_ROOT / "UniXNU-x910-ipados27",
    "unixnu": PROJECT_ROOT / "UniXNU-ipados27",
    "sheng": PROJECT_ROOT / "UniXNU-sheng-ipados27",
    "sm8550_common": PROJECT_ROOT / "UniXNU-sm8550-common-ipados27",
    "payload": PROJECT_ROOT / "x910-payload",
    "rounds": PROJECT_ROOT / "x910-payload/rounds",
    "host_work": HOME / "x910-work/ipados",
    "setup": HOME / "Proyectos/x910-setup",
    "ipsw": Path("/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446"),
    "data_project": Path("/Volumes/DATA/Proyectos/x910/iPad OS"),
}
CAMERA_DIR = HOME / "Documents/PS4 Camera"
CAMERA_SCRIPT = CAMERA_DIR / "obs_shot.py"
CAMERA_PYTHON = CAMERA_DIR / ".venv/bin/python"
TABLET_GATE = HOME / ".config/x910-bridge/tablet-available"

def command(argv, timeout=15, cwd=None):
    try:
        p = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, check=False)
        return {"ok": p.returncode == 0, "returncode": p.returncode,
                "stderr_tail": p.stderr.decode(errors="replace")[-350:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": type(exc).__name__}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mac", "camera", "tablet"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": 1, "mode": args.mode,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "host": {"system": platform.system(), "architecture": platform.machine(),
                 "os": platform.mac_ver()[0], "python": platform.python_version()},
        "paths_present": {k: p.is_dir() for k, p in CHECKED_PATHS.items()},
        "commands_present": {k: shutil.which(k) is not None
                             for k in ["git", "adb", "ffmpeg", "python3", "swift"]},
        "device_contacted": False,
    }
    if args.mode == "camera":
        result["camera"] = {
            "script_present": CAMERA_SCRIPT.is_file(),
            "venv_present": CAMERA_PYTHON.is_file(),
            "method": "existing OBS WebSocket helper (obs_shot.py)",
        }
        if CAMERA_SCRIPT.is_file() and CAMERA_PYTHON.is_file():
            shot = args.output / "tablet-camera.png"
            camera_result = command([str(CAMERA_PYTHON), str(CAMERA_SCRIPT),
                                     str(shot)], timeout=20, cwd=CAMERA_DIR)
            result["camera"]["capture"] = camera_result
            result["camera"]["image_saved"] = shot.is_file() and shot.stat().st_size > 100
        else:
            result["camera"]["capture"] = "not_attempted"
    elif args.mode == "tablet":
        # Explicit owner-controlled gate. Its presence does not authorize writes.
        if not TABLET_GATE.is_file():
            result["tablet"] = "skipped: create ~/.config/x910-bridge/tablet-available after owner approval"
        elif shutil.which("adb"):
            check = subprocess.run(["adb", "devices"], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, timeout=15, check=False)
            lines = check.stdout.decode(errors="replace").splitlines()[1:]
            states = [line.split()[1] for line in lines if len(line.split()) >= 2]
            result["tablet"] = {"adb_returncode": check.returncode,
                                "device_states": states, "device_count": len(states),
                                "adb_serials_redacted": True}
            result["device_contacted"] = True
        else:
            result["tablet"] = "adb missing"
    (args.output / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    print("X910 bridge probe complete (read-only).")
    print("mode:", args.mode)
    print("device_contacted:", result["device_contacted"])
    if args.mode == "camera":
        print("camera_capture:", result["camera"].get("image_saved", False))
    if args.mode == "tablet":
        print("tablet:", result.get("tablet"))

if __name__ == "__main__":
    main()
