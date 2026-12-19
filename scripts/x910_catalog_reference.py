#!/usr/bin/env python3
"""Read one signed-out reference window from an already paired Apple device.

Use only when the owner has selected the physical reference. The operator
opens the native app. No app control, pairing, sign-in or stored logs.
A USB stream lacks the X910 activity/endpoint labels. Compare ordering and
task completions only. Record visible content separately.
"""
import argparse
import asyncio
import json
import re
from pathlib import Path

from x910_ams_observe import catalog_error_timeline, summarize_transport_tasks


SCOPES = {
    "appstore": ("AppStore", "jetpackassetd", "appstored", "storekitd", "itunesstored"),
    "music": ("Music", "musicd", "itunescloudd", "itunesstored"),
}
MARKERS = {
    "mescal_session_failed": "mescal session failure",
    "token_encoding_failed": "token request encoding failed",
    "hardware_info": "failed to fetch hardware info",
}
TASK = re.compile(r"^Task <([0-9a-fA-F-]{36})>\.<([0-9]{1,10})> (.+)$")
EXCLUDED = ("request headers", "response with headers", "request body", "response body",
            "authorization:", "set-cookie:", "current request url:")


def transport_event(text):
    if "summary for " in text:
        codes = re.findall(r"\bresponse_status=([1-5]\d{2})(?=[,}])", text)
        cached = re.findall(r"\bcache_hit=(true|false|1|0)(?=[,}])", text)
        if len(codes) != 1 or len(cached) != 1:
            return None
        source = "cache" if cached[0] in ("true", "1") else "network"
        return f"summary status={codes[0]} source={source}"
    if text.startswith("resuming, timeouts("):
        return "resumed"
    if text.startswith("finished successfully"):
        return "finished_successfully"
    if text.startswith("finished with error [-999]"):
        return "finished_with_error code=-999"
    if text.startswith("finished with error"):
        return "finished_with_error"
    return None


class Window:
    def __init__(self, scope):
        self.scope = scope
        self.seen = set()
        self.processes = {}
        self.tasks = {}
        self.times = {}
        self.failures = {}
        self.truncated = False
        self.restarted = set()

    def feed(self, entry):
        process = Path(entry.filename).name
        if process not in SCOPES[self.scope]:
            return
        text = entry.message
        if not text or len(text) > 4096:
            return
        lower = text.lower()
        if any(s in lower for s in EXCLUDED):
            return
        if self.processes.setdefault(process, entry.pid) != entry.pid:
            self.restarted.add(process)
            return
        self.seen.add(process)
        micros = round(entry.timestamp.timestamp() * 1_000_000)
        if entry.label and entry.label.subsystem.lower() in ("com.apple.cfnetwork", "com.apple.network"):
            match = TASK.match(text)
            if not match:
                return
            stage = transport_event(match[3])
            if not stage:
                return
            key = (match[1], match[2])
            tasks = self.tasks.setdefault(process, {})
            if len(tasks) >= 128 and key not in tasks:
                self.truncated = True
                return
            tasks.setdefault(key, set()).add(stage)
            timing = self.times.setdefault(process, {}).setdefault(key, {})
            timing[stage] = min(micros, timing.get(stage, micros))
        else:
            for marker, phrase in MARKERS.items():
                if phrase in lower:
                    timing = self.failures.setdefault(process, {})
                    timing[marker] = min(micros, timing.get(marker, micros))

    def result(self):
        # Exclude a restarted process entirely. Its first failure and network
        # summary might otherwise describe different launches.
        active = self.seen - self.restarted
        def usable(mapping):
            return {name: mapping[name] for name in sorted(active) if name in mapping}
        tasks = usable(self.tasks)
        target = SCOPES[self.scope][0]
        return {
            "scope": self.scope,
            "target_process_observed": target in active,
            "processes_seen": sorted(self.seen),
            "excluded_after_restart": sorted(self.restarted),
            "task_limit_reached": self.truncated,
            "catalog_transport_tasks": {name: summarize_transport_tasks(items)
                                        for name, items in tasks.items()},
            "catalog_error_timeline": catalog_error_timeline(
                tasks, usable(self.times), usable(self.failures), {}, {}, {}),
            "activity_attribution": "unavailable",
            "visible_content": "requires_independent_observation",
        }


async def collect(scope, build, seconds):
    from pymobiledevice3 import usbmux
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.os_trace import OsActivityStreamFlag, OsTraceService

    devices = [d for d in await asyncio.wait_for(usbmux.list_devices(), 8) if d.connection_type == "USB"]
    if len(devices) != 1:
        return {"state": "no_unique_usb_reference"}
    device = await asyncio.wait_for(create_using_usbmux(serial=devices[0].serial, autopair=False), 10)
    try:
        if not device.paired:
            return {"state": "existing_pairing_required"}
        values = device.all_values
        model = values.get("ProductType", "")
        if not re.fullmatch(r"(?:iPad|iPhone)\d{1,2},\d{1,2}", model) or values.get("BuildVersion") != build:
            return {"state": "reference_mismatch"}
        window = Window(scope)
        flags = int(OsActivityStreamFlag.NO_SENSITIVE | OsActivityStreamFlag.INFO)
        state = "stream_ended"
        received = False
        try:
            async with asyncio.timeout(seconds):
                async with OsTraceService(device) as service:
                    async for entry in service.syslog(stream_flags=flags):
                        if not received:
                            print("Flujo USB activo. Abre la vista elegida en la app original.", flush=True)
                            received = True
                        window.feed(entry)
        except TimeoutError:
            state = "sampled" if received else "no_events"
        except Exception:
            state = "interrupted"
        return {**window.result(), "state": state, "build": build, "model": model}
    finally:
        await device.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--build", default="24A446")
    parser.add_argument("--seconds", type=int, default=75)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"\d{2}[A-Z]\d{2,5}[a-z]?", args.build) or not 10 <= args.seconds <= 180:
        parser.error("Expected an Apple build and a 10 to 180 second window")
    if args.out.exists() or args.out.is_symlink():
        parser.error("Use a new report path")
    try:
        result = asyncio.run(collect(args.scope, args.build, args.seconds))
    except ImportError:
        raise SystemExit("Use the existing pymobiledevice3 reference environment") from None
    except Exception:
        raise SystemExit("Reference stream unavailable") from None
    with args.out.open("x") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(result["state"])
    if result["state"] != "sampled" or not result.get("target_process_observed"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
