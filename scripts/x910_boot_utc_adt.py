#!/usr/bin/env python3
"""Prepare a local diagnostic UTC handoff; never copy identifiers or secrets."""
import argparse,json,struct,time
from pathlib import Path
from x910_product_profile_candidate import parse_dt

def candidate(raw,seconds):
    if not isinstance(seconds,int) or not 1577836800<=seconds<=4102444799:raise ValueError('UTC range')
    nodes=parse_dt(raw);ids=[p['value'].rstrip(b'\0') for n in nodes.values() for k,p in n['properties'].items() if k in ('serial-number','mlb-serial-number')]
    if len(ids)!=2 or any(v!=b'X910-LOCAL' for v in ids):raise ValueError('local diagnostic identity required')
    chosen=nodes.get('/chosen');key='unixnu-utc-seconds'
    if not chosen or key in chosen['properties']:raise ValueError('chosen unavailable or UTC already set')
    field=struct.pack('<32sIQ',key.encode(),8,seconds);pos=chosen['properties_end'];at=chosen['at'];count=chosen['property_count']
    out=bytearray(raw[:pos]+field+raw[pos:]);struct.pack_into('<I',out,at,count+1)
    undo=bytearray(out[:pos]+out[pos+len(field):]);struct.pack_into('<I',undo,at,count)
    if bytes(undo)!=raw:raise ValueError('unrelated byte changes')
    if parse_dt(out)['/chosen']['properties'][key]['value']!=struct.pack('<Q',seconds):raise ValueError('UTC round-trip')
    return bytes(out)

def refresh(template: bytes, previous: bytes, seconds: int) -> bytes:
    """Refresh a previously seeded local tree only if its source is reproducible."""
    chosen = parse_dt(previous).get("/chosen", {})
    field = chosen.get("properties", {}).get("unixnu-utc-seconds", {})
    value = field.get("value", b"")
    if len(value) != 8:
        raise ValueError("Expected one 64-bit UTC seed")
    old, = struct.unpack("<Q", value)
    if candidate(template, old) != previous:
        raise ValueError("Previous ADT differs from the local template outside the UTC seed")
    result = candidate(template, seconds)
    # candidate appends the 36-byte property header and eight value bytes.
    start = parse_dt(previous)["/chosen"]["properties_end"] - 8
    if previous[:start] + struct.pack("<Q", seconds) + previous[start + 8:] != result:
        raise ValueError("Unexpected change outside the UTC value")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adt", type=Path, required=True, help="Local unseeded diagnostic ADT")
    parser.add_argument("--refresh-from", type=Path, help="Require a byte-identical prior seeded build")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    template = args.adt.read_bytes()
    seconds = int(time.time())
    raw = (refresh(template, args.refresh_from.read_bytes(), seconds)
           if args.refresh_from is not None else candidate(template, seconds))
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "kernel.macho.adt").write_bytes(raw)
    report = {
        "real_host_utc_seconds": seconds,
        "changed_property": "/chosen/unixnu-utc-seconds",
        "previous_seed_verified": args.refresh_from is not None,
        "unrelated_bytes_preserved": True,
        "local_unique_identity_preserved": True,
        "device_touched": False,
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Real UTC diagnostic handoff prepared with unchanged local identity")


if __name__ == "__main__":
    main()
