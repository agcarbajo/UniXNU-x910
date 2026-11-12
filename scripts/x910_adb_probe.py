#!/usr/bin/env python3
"""Find or install Google's ADB on the Mac and perform only 'adb devices -l'.

This script MUST NOT execute adb shell, push, pull, reboot, sideload or flash.
Logs and reports intentionally exclude device serials and raw ADB output.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlparse
import zipfile

GOOGLE_ZIP = "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip"
HOME = Path.home()
INSTALL_BASE = HOME / "x910-work/ipados/tools"
INSTALL_DIR = INSTALL_BASE / "platform-tools"


def call(argv, timeout=20):
    try:
        return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return exc


def candidates():
    found = shutil.which("adb")
    entries = [
        Path(found) if found else None,
        Path("/usr/local/bin/adb"),
        Path("/opt/homebrew/bin/adb"),
        HOME / "Library/Android/sdk/platform-tools/adb",
        HOME / "Library/Android/Sdk/platform-tools/adb",
        HOME / "Android/Sdk/platform-tools/adb",
        HOME / "Proyectos/platform-tools/adb",
        HOME / "Proyectos/x910-setup/platform-tools/adb",
        HOME / "Proyectos/x910-setup/tools/platform-tools/adb",
        HOME / "x910-work/ipados/platform-tools/adb",
        INSTALL_DIR / "adb",
    ]
    seen = set()
    for item in entries:
        if item is not None and str(item) not in seen:
            seen.add(str(item))
            yield item


def working_adb():
    for item in candidates():
        if not item.is_file() or not os.access(str(item), os.X_OK):
            continue
        p = call([str(item), "version"], timeout=12)
        if isinstance(p, subprocess.CompletedProcess) and p.returncode == 0:
            description = p.stdout.decode(errors="replace").splitlines()
            return item, (description[0][:100] if description else "ADB")
    return None, None


def download_and_install():
    """Install exclusively in x910-work, without sudo or global PATH edits."""
    if platform.system() != "Darwin":
        raise RuntimeError("Installation only supported on macOS")
    parsed = urlparse(GOOGLE_ZIP)
    if parsed.scheme != "https" or parsed.hostname != "dl.google.com":
        raise RuntimeError("Refusing non-Google download")
    INSTALL_BASE.mkdir(parents=True, exist_ok=True)
    # Do not overwrite an existing platform-tools install.
    if INSTALL_DIR.exists():
        raise RuntimeError("Existing platform-tools directory is unusable; refusing overwrite")
    with tempfile.TemporaryDirectory(prefix=".x910-adb-", dir=str(INSTALL_BASE)) as t:
        temp = Path(t)
        archive = temp / "platform-tools.zip"
        command = [
            "/usr/bin/curl", "--fail", "--location", "--silent", "--show-error",
            "--proto", "=https", "--proto-redir", "=https",
            "--connect-timeout", "20", "--max-time", "180", "--output",
            str(archive), GOOGLE_ZIP,
        ]
        proc = call(command, timeout=195)
        if not isinstance(proc, subprocess.CompletedProcess) or proc.returncode != 0:
            raise RuntimeError("Official Google download failed")
        if not (10_000 < archive.stat().st_size < 120_000_000):
            raise RuntimeError("Unexpected archive size")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        with zipfile.ZipFile(archive) as zf:
            total_uncompressed = 0
            members = zf.infolist()
            if not members:
                raise RuntimeError("Empty Google Platform Tools archive")
            for m in members:
                parts = Path(m.filename).parts
                # Strictly prevent parent traversal, outside paths and symlinks.
                mode = (m.external_attr >> 16) & 0xffff
                if (not parts or parts[0] != "platform-tools" or
                    any(x in ("", ".", "..") for x in parts) or
                    m.filename.startswith("/") or
                    stat.S_IFMT(mode) == stat.S_IFLNK):
                    raise RuntimeError("Unexpected archive member path or link")
                total_uncompressed += m.file_size
                if total_uncompressed > 250_000_000:
                    raise RuntimeError("Archive uncompressed contents too large")
            extract_to = temp / "unzipped"
            extract_to.mkdir()
            zf.extractall(extract_to)
            folder = extract_to / "platform-tools"
            adb = folder / "adb"
            if not adb.is_file():
                raise RuntimeError("Google archive lacks adb")
            for exe in ("adb", "fastboot"):
                target = folder / exe
                if target.is_file():
                    target.chmod(target.stat().st_mode | stat.S_IXUSR)
            probe = call([str(adb), "version"], timeout=15)
            if not isinstance(probe, subprocess.CompletedProcess) or probe.returncode != 0:
                raise RuntimeError("Downloaded adb failed version check")
            folder.rename(INSTALL_DIR)
        return digest


def inspect_devices(binary):
    # No raw stdout/stderr copied into JSON or printed to GitHub logs.
    res = call([str(binary), "devices", "-l"], timeout=25)
    if not isinstance(res, subprocess.CompletedProcess):
        return {"status": "error", "error": type(res).__name__}
    states = []
    if res.returncode == 0:
        for line in res.stdout.decode(errors="replace").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] != "List" and parts[1] in (
                "device", "recovery", "unauthorized", "offline", "sideload", "bootloader"):
                states.append(parts[1])
        return {"status": "ok", "device_count": len(states), "device_states": states,
                "serials_redacted": True}
    return {"status": "error", "returncode": res.returncode,
            "stderr_redacted": True}


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    report = {
        "schema": 1, "mode": "adb",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "device_contacted": False,
        "method": "adb devices -l only",
    }
    try:
        binary, version = working_adb()
        if binary is None:
            report["adb_install"] = "required"
            report["official_download_sha256"] = download_and_install()
            binary, version = working_adb()
            report["adb_install"] = "installed_google_platform_tools"
        else:
            report["adb_install"] = "existing_working_installation"
        if binary is None:
            raise RuntimeError("No valid adb after installation")
        report["adb_location"] = (
            "private_x910_tools" if binary == INSTALL_DIR / "adb"
            else "existing_local_installation"
        )
        report["adb_version"] = version
        report["device_contacted"] = True
        report["adb"] = inspect_devices(binary)
    except Exception as exc:
        report["error"] = str(exc)[:160]
    (a.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("ADB setup:", report.get("adb_install", "unknown"))
    print("ADB version:", report.get("adb_version", "unavailable"))
    print("ADB device states:", report.get("adb", {}).get("device_states", []))
    print("ADB count:", report.get("adb", {}).get("device_count", 0))
    if "error" in report:
        print("ADB setup error:", report["error"])
        raise SystemExit(1)
    if report.get("adb", {}).get("status") != "ok":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
