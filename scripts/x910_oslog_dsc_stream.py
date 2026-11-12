#!/usr/bin/env python3
"""One-shot, read-only transfer of the actual X910 OSLog DSC cache (~189 MB).

Use28 ESP/local files and TWRP must match the approved baselines before
reboot. Only reads /private/var/db/uuidtext/dsc/<32hex> via the existing
authenticated TCP helper. Streams to a private temp file on the Mac instead
of keeping 189 MB in Python RAM. Never modifies the device's partitions.
Returns to TWRP, verifies by ADB; if this fails, do not launch further tests.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import time

import x910_services_live as base
from x910_ams_observe import permitted_boot, try_rescue
import x910_oslog_offline as offline
import x910_oslog_selective_export as export

DSC_REMOTE_DIR = "/private/var/db/uuidtext/dsc"
MAX_DSC_BYTES = 225 * 1024**2   # 225 MiB < helper's hard 256 MiB cap
SOCKET_IDLE_TIMEOUT = 80
TRANSFER_WALL_LIMIT = 13 * 60


def dsc_candidates(listing):
    """Only actual, well-formed filename(s) from the device, never guessed."""
    if not listing.get("ok"):
        return []
    return [x for x in listing.get("entries", []) if
            isinstance(x.get("name"), str) and
            re.fullmatch(r"[0-9a-fA-F]{32}", x["name"]) and
            isinstance(x.get("bytes"), int) and
            0 < x["bytes"] <= MAX_DSC_BYTES]


def read_line(reader):
    line = reader.readline(512)
    if not line or len(line) > 511 or not line.endswith(b"\n"):
        raise ValueError("Invalid authenticated helper response")
    return line.decode("ascii", errors="replace").strip()


def stream_payload(reader, writer, size, *, chunk_size=512 * 1024,
                   deadline=None, monotonic=time.monotonic):
    """Bounded, streaming reader; no 189-MB in-memory response allocation."""
    if not 0 < size <= MAX_DSC_BYTES:
        raise ValueError("Refusing unexpected DSC length")
    digest = hashlib.sha256()
    remaining = size
    prefix = b""
    while remaining > 0:
        if deadline is not None and monotonic() > deadline:
            raise TimeoutError("Bounded DSC transfer time exceeded")
        chunk = reader.read(min(chunk_size, remaining))
        if not chunk:
            raise EOFError("Truncated DSC transfer")
        if not prefix:
            prefix = chunk[:4]
        digest.update(chunk)
        writer.write(chunk)
        remaining -= len(chunk)
    if prefix not in (b"hcsd", b"dsch"):
        raise ValueError("Unexpected DSC file signature")
    return digest.hexdigest()


def copy_dsc_from_helper(host, remote_basename, private_path, expected_size):
    if not re.fullmatch(r"[0-9a-fA-F]{32}", remote_basename):
        return None, "invalid_filename"
    if not isinstance(expected_size, int) or not 0 < expected_size <= MAX_DSC_BYTES:
        return None, "outside_size_limit"
    if private_path.is_symlink() or private_path.parent.is_symlink():
        return None, "symlink_path"
    if private_path.exists():
        if private_path.is_file() and private_path.stat().st_size == expected_size:
            header = private_path.open("rb").read(4)
            if header in (b"hcsd", b"dsch"):
                return {"bytes": expected_size,
                        "sha256": offline.digest(private_path)}, "reused"
        return None, "existing_mismatch"
    private_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = private_path.with_name(private_path.name + ".x910part")
    if temp.exists() or temp.is_symlink():
        return None, "stale_partial"
    token_path = base.HOME / "x910-work/remote-token"
    if not token_path.is_file():
        return None, "token_missing"
    token = token_path.read_text().strip()
    if len(token) < 16 or "\n" in token or "\r" in token:
        return None, "invalid_token"
    if not re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", host):
        return None, "invalid_helper_host"
    remote_name = DSC_REMOTE_DIR + "/" + remote_basename
    sock = None
    try:
        started = time.monotonic()
        sock = socket.create_connection((host, 7910), timeout=20)
        sock.settimeout(SOCKET_IDLE_TIMEOUT)
        # Do not print token, host, private DSC path, or binary contents.
        with sock.makefile("rb") as reader:
            sock.sendall((token + "\n").encode())
            if not read_line(reader).startswith("X910 remote ready"):
                return None, "helper_auth_failed"
            sock.sendall(("cat " + remote_name + "\n").encode())
            response = read_line(reader)
            if response != "OK " + str(expected_size):
                return None, "length_or_access_mismatch"
            with temp.open("xb") as out:
                os.chmod(temp, 0o600)
                digest = stream_payload(
                    reader, out, expected_size,
                    deadline=started + TRANSFER_WALL_LIMIT)
                out.flush()
                os.fsync(out.fileno())
            temp.rename(private_path)
            return {"bytes": expected_size, "sha256": digest}, "copied"
    except (OSError, TimeoutError, EOFError, ValueError) as e:
        return None, "transfer_" + type(e).__name__
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        if temp.exists():
            temp.unlink(missing_ok=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", required=True, type=Path)
    args = a.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base.OUT = args.out
    report = {"schema": 1, "mode": "dsc_stream_approved_use28",
              "created_utc": datetime.now(timezone.utc).isoformat(),
              "status": "starting", "boot_attempted": False,
              "recovery_verified": False, "tablet_partitions_written": False,
              "apple_credentials_used": False, "candidate_count": 0,
              "candidate_bytes": [], "copy_statuses": [], "copied_count": 0}
    adb = base.adb()
    host = None
    folder = None

    def stage(status):
        report["status"] = status
        print("X910 DSC transfer:", status, flush=True)

    try:
        source = offline.best_inventory()
        if source is None:
            stage("ABORT_no_verified_log_archive")
            return
        folder, manifest = source
        previous = folder / "string-deps-inventory.json"
        if previous.is_symlink() or not previous.is_file():
            stage("ABORT_no_previous_UUIDText_manifest")
            return
        report["preflight"] = permitted_boot(adb)
        if not report["preflight"].get("ok"):
            stage("ABORT_TWRP_or_use28_preflight")
            return
        if shutil.disk_usage(str(folder)).free < 8 * 1000**3:
            stage("ABORT_low_disk")
            return
        stage("approved_recovery_verified")
        p = base.run([adb, "reboot"], timeout=25)
        if p is None or p.returncode:
            stage("ABORT_reboot_failed")
            return
        report["boot_attempted"] = True
        stage("approved_boot_requested")
        for _ in range(23):
            time.sleep(12)
            ok, ip, _ = base.remote_call("alive SpringBoard", timeout=25)
            if ok:
                host = ip
                break
        if host is None:
            stage("NO_authenticated_helper")
            return
        base.remote_call("waitready 90", host=host, timeout=115)
        listing = export.list_recent(host, DSC_REMOTE_DIR, "")
        choices = dsc_candidates(listing)
        report["candidate_count"] = len(choices)
        report["candidate_bytes"] = [c["bytes"] for c in choices[:3]]
        if not choices:
            stage("NO_SUPPORTED_DSC_FILES")
            return
        # One DSC file is sufficient for the current X910 log archive.
        selected = choices[0]
        name, size = selected["name"], selected["bytes"]
        private = folder / "uuidtext" / "dsc" / name.upper()
        stage("streaming_one_real_DSC")
        result, method = copy_dsc_from_helper(host, name, private, size)
        report["copy_statuses"].append(method)
        if result is None:
            stage("DSC_COPY_FAILED")
            return
        report["copied_count"] = 1
        # Atomic Mac-private manifest, read by existing 15-minute reparse.
        # No raw filenames or hashes are placed in the GitHub artifact.
        local_manifest = folder / "dsc-inventory.json"
        if local_manifest.is_symlink():
            stage("ABORT_private_manifest_symlink")
            return
        new = {"schema": 1, "status": "complete",
               "copies": [{"kind": "dsc", "folder": "dsc",
                           "file": name.upper(), **result}]}
        pending = folder / "dsc-inventory.pending"
        if pending.exists() or pending.is_symlink():
            stage("ABORT_stale_manifest_pending")
            return
        try:
            with pending.open("x") as out:
                pending.chmod(0o600)
                json.dump(new, out, indent=2)
                out.write("\n")
            pending.replace(local_manifest)
        finally:
            pending.unlink(missing_ok=True)
        stage("DSC_COPY_COMPLETE")
    except Exception as exc:
        stage("ERROR_" + type(exc).__name__)
    finally:
        if report["boot_attempted"] and adb:
            if base.adb_state(adb) == "recovery":
                report["recovery_verified"] = True
            else:
                if host:
                    ok, _, _ = base.remote_call("reboot", host=host, timeout=30)
                    report["reboot_requested"] = ok
                    if not ok:
                        report["rescue_attempt"] = try_rescue(host)
                report["recovery_verified"] = base.wait_recovery(adb, seconds=260)
        (args.out / "report.json").write_text(
            json.dumps(report, indent=2) + "\n")
        print("X910 DSC transfer: recovery verified",
              report["recovery_verified"], flush=True)


if __name__ == "__main__":
    main()
