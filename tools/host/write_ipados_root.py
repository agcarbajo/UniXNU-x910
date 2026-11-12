"""Write the SHNGROOT root image (manifest + unchanged OS and SystemOS) into the X910 ipadosroot partition.

Same layout as UniXNU's userdata builder (scripts/unixnu/userdata.py), which sheng's NativeUfs reads:

    0x000000  manifest block (4096 bytes), zero padding to 1 MiB
    0x100000  window "OS"        raw OS disk (expanded UDIF, 512-byte sectors), 1 MiB aligned
    ....      window "SystemOS"  raw SystemOS cryptex disk, 1 MiB aligned

No 9 GiB image is assembled locally: the manifest and both windows are streamed in 64 MiB chunks. Each chunk is
pushed to tablet RAM, its SHA-256 is checked there, written with dd at its absolute offset of /dev/block/sda (the
running TWRP kernel has not re-read the new GPT entry), read back and checked again. Every offset is bounded by GPT
entry 37 as read from the disk. The manifest block is written last, so an interrupted run never looks complete.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import uuid

import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
MIB = 1 << 20
CHUNK = 64 * MIB
FIRST, LAST = 216293376, 249716479            # ipadosroot, 4096-byte LBAs
PART_BYTES = (LAST - FIRST + 1) * 4096
DISK = '/dev/block/sda'
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'
WINDOWS = [
    ('OS', ROOT/'artifacts/ipados-root/os-raw.img', 6077580800,
     'e5634d04a8ac35f024845f583394e0a35deb26a04cb0c00286a8674e25a9a4f2'),
    ('SystemOS', ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/044-76034-038.dmg', 3303014400,
     'b4908cde41d23e6bc05e6af51a2c9eeb00cf0f863a6a18b1600c96a3fd70414f'),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def layout():
    entries, cursor = [], MIB
    for name, path, size, digest in WINDOWS:
        if path.stat().st_size != size:
            raise SystemExit(f'{path} is not the expected {size}-byte {name} window')
        entries.append((name, path, cursor, size, digest))
        cursor += (size + MIB - 1) // MIB * MIB
    if cursor > PART_BYTES // 4:
        raise SystemExit('Root image would leave less than three quarters of the partition for Data')
    header = bytearray(4096)
    header[0:8] = b'SHNGROOT'
    struct.pack_into('<IIQ', header, 8, 1, len(entries), cursor)
    for index, (name, _, offset, size, digest) in enumerate(entries):
        struct.pack_into('<32sQQII32s40s', header, 24 + 128 * index, name.encode(), offset, size, 512, 1,
                         bytes.fromhex(digest), bytes(40))
    header[4064:4096] = hashlib.sha256(bytes(header[:4064])).digest()
    return entries, cursor, bytes(header)


def guard():
    out = remote.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(blockdev --getsize64 {DISK})" = 1022839750656
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 20
dd if={DISK} bs=4096 skip=2 count=2 2>/dev/null | sha256sum
''')
    if out.split()[0] != GPT_ARRAY:
        raise SystemExit('GPT is not the verified ipadosroot layout')
    entry = remote.exec_out('dd', 'if='+DISK, 'bs=4096', 'skip=2', 'count=2')[36*128:37*128]
    name = entry[56:56+20].decode('utf-16le')
    if struct.unpack_from('<QQ', entry, 32) != (FIRST, LAST) or name != 'ipadosroot':
        raise SystemExit('GPT entry 37 is not ipadosroot at the planned LBAs')


def write_chunk(data, absolute, folder, label):
    """absolute: byte offset on the disk, MiB aligned."""
    if absolute % MIB or absolute < FIRST*4096 or absolute + len(data) > (LAST+1)*4096:
        raise SystemExit('Chunk outside ipadosroot')
    digest = sha(data)
    local = folder/'chunk.bin'
    local.write_bytes(data)
    subprocess.run(['adb', '-s', remote.SERIAL, 'push', str(local), '/tmp/x910-root-chunk'], check=True,
                   capture_output=True, timeout=600)
    blocks = (len(data) + MIB - 1) // MIB
    exact = len(data) % MIB == 0
    count_arg = f'count={blocks}' if exact else f'count={len(data)} iflag=count_bytes'
    remote.shell(f'''set -eu
test "$(sha256sum /tmp/x910-root-chunk | cut -d' ' -f1)" = {digest}
dd if=/tmp/x910-root-chunk of={DISK} bs=1048576 seek={absolute // MIB} conv=notrunc,fsync 2>/dev/null
test "$(dd if={DISK} bs=1048576 skip={absolute // MIB} {count_arg} 2>/dev/null | sha256sum | cut -d' ' -f1)" = {digest}
rm -f /tmp/x910-root-chunk
''', timeout=600)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'write'])
    parser.add_argument('--resume-from', type=int, default=0, help='Skip chunks already verified (index from the log)')
    args = parser.parse_args()
    entries, image_bytes, header = layout()
    folder = ROOT/'artifacts/ipados-root'
    plan = dict(partition='ipadosroot', first_lba=FIRST, last_lba=LAST, image_bytes=image_bytes,
                manifest_sha256=sha(header),
                windows=[dict(name=n, offset=o, size=s, sha256=d) for n, _, o, s, d in entries])
    (folder/'root-plan.json').write_text(json.dumps(plan, indent=2)+'\n')
    (folder/'manifest-block.bin').write_bytes(header)
    print(json.dumps(plan, indent=2))
    if args.action == 'plan':
        return
    guard()
    log = (folder/'root-write.log').open('a')
    index = 0
    base = FIRST*4096
    for name, path, offset, size, digest in entries:
        whole = hashlib.sha256()
        with path.open('rb') as f:
            done = 0
            while done < size:
                data = f.read(min(CHUNK, size - done))
                whole.update(data)
                if index >= args.resume_from:
                    chunk_digest = write_chunk(data, base + offset + done, folder, name)
                    log.write(f'{datetime.now(timezone.utc).isoformat()} chunk {index} {name} +{done} {len(data)} {chunk_digest}\n')
                    log.flush()
                done += len(data)
                index += 1
                if index % 10 == 0:
                    print(f'{name}: {done*100//size}%', flush=True)
        if whole.hexdigest() != digest:
            raise SystemExit(f'{name} source changed while writing')
    # Manifest last: a 1 MiB block of the 4 KiB manifest and zero padding.
    write_chunk(header + bytes(MIB - len(header)), base, folder, 'manifest')
    log.write(f'{datetime.now(timezone.utc).isoformat()} manifest {sha(header)}\n')
    record = dict(plan, status='root image written; every chunk and the manifest verified by readback',
                  completed_utc=datetime.now(timezone.utc).isoformat(), serial=remote.SERIAL)
    (folder/'root-write-record.json').write_text(json.dumps(record, indent=2)+'\n')
    print('PASS root image written and verified')


if __name__ == '__main__':
    main()
