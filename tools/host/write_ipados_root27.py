"""Write the iPadOS 27 (24A446) root (SHNGROOT v2 at 16 GiB) into a NEW region of the X910 ipadosroot partition.

Modelled on tools/write_ipados_root.py (iOS 17, SHNGROOT v1 at offset 0, untouched). Layout, all offsets in bytes
FROM THE START OF THE ipadosroot PARTITION (GPT entry 37, LBA 216293376..249716479, 4096-byte LBAs):

    [0, 8948 MiB)          iOS 17 root (SHNGROOT v1, OS17, SystemOS17)          never written, hashed before/after
    16 GiB                 SHNGROOT v2 manifest block (4096 B), zero padded to 1 MiB, written LAST
    16 GiB + 1 MiB         window "OS"             OS27 raw APFS disk, 9613344768 B  (block_size 512, flags 1)
    ....                   window "SystemOS"       SystemOS27 raw APFS,  6016729088 B  (block_size 512, flags 1)
    ....                   object "OS.vroot"       32 B per 4 KiB block of OS27       (block_size 4096, flags 3)
    ....                   object "SystemOS.vroot" 32 B per 4 KiB block of SystemOS27 (block_size 4096, flags 3)
    end ~30.67 GiB         every object 1 MiB aligned; the region is capped at 32 GiB (Data 27 is planned there)
    [111 GiB, end)         iOS 17 SHNGDATA Data store + log/export                never written, hashed before/after

Manifest format = UniXNU scripts/unixnu/userdata.py version 2 (little endian): "SHNGROOT", u32 version 2, u32 count,
u64 image_bytes, count x 128-byte entries {char name[32], u64 offset, u64 size, u32 block_size, u32 flags, u8 sha256[32],
40 reserved}, SHA-256 of bytes 0..4063 at 4064. Entry offsets are partition-relative (as in upstream, where the
manifest sits at partition offset 0), and image_bytes is the END of the 27 region relative to the partition start,
so upstream's RootLayout.h bounds checks hold unchanged; a reader only has to fetch the manifest at partition LBA
+4194304 (16 GiB / 4096) instead of +0 and must additionally require every entry offset >= 16 GiB + 4096.

Each 64 MiB chunk is pushed to tablet RAM, its SHA-256 checked there, written with dd at its absolute offset of
/dev/block/sda, read back and checked again; every write offset is bounded twice (here and in the tablet shell) to
[16 GiB, end of the 27 region). Before the first chunk the 1 MiB manifest area is zeroed, so an interrupted run never
looks complete; after the last chunk every object is re-hashed whole on the tablet, then the manifest is written.
`--dry-run` prints the plan and never runs adb. Host unit tests: tools/test_write_ipados_root27.py.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ART17 = ROOT/'artifacts/ipados-root'
ART = ROOT/'artifacts/ipados-root27'
KIB, MIB, GIB = 1 << 10, 1 << 20, 1 << 30
LBA = 4096
CHUNK = 64 * MIB
FIRST, LAST = 216293376, 249716479            # ipadosroot, 4096-byte LBAs (GPT entry 37)
PART_BYTES = (LAST - FIRST + 1) * LBA         # 136901033984
DISK = '/dev/block/sda'
DISK_BYTES = 1022839750656
GPT_ARRAY = '69c0b69f7c9af53c4c34b755d8a974fdfd9bfeb861bf7e5a38c6c8b916056afb'
BASE = 16 * GIB                               # contract with the X910 ShengUfs fork: SHNGROOT v2 lives here
REGION_LIMIT = 32 * GIB                       # the 27 root never reaches the planned Data 27 window
ROOT17_END = 8948 * MIB                       # end of the iOS 17 SHNGROOT v1 image (root-plan.json image_bytes)
TAIL17_START = 111 * GIB                      # iOS 17 SHNGDATA (first LBA 245448319 = 111.22 GiB) and its log
SHNGDATA17_LBA = 245448319                    # absolute LBA on sda
ROOT17_MANIFEST_SHA = 'bc908a6cf66491055077798550660f40128bfe6dce2fdc0db56e6af96511208d'
OWNER_ANCHOR_SHA = 'dbae4972be0dea5484c4796678c93c15cb7346319ed31c3f085ebee5caa9605f'
INPUTS = Path('/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446')
WINDOWS = [
    ('OS', INPUTS/'043-68950-668.dmg', 9613344768, '8a12cdad43f8f0d33dadcf01a800a560222baf40c05f71374c460ba57ba3a739'),
    ('SystemOS', INPUTS/'043-69086-713.dmg', 6016729088, 'd5b4873d35c85f96eaafaa31c59602b485afe33b5067eff1af67ba31204cdb4a'),
]
POLICIES = [('OS', ART/'policy-os'), ('SystemOS', ART/'policy-systemos')]
RATE_17 = 9382658048 / 331.0                  # bytes/s of the iOS 17 root write (root-write.log, 21:11:12-21:16:43)


class Bounds(Exception):
    """A write would leave [BASE, region end) or touch a protected range. Never caught by this tool."""


def protected_ranges():
    """Partition-relative byte ranges that must never be written: (start, end, what)."""
    return [(0, ROOT17_END, 'iOS 17 root (SHNGROOT v1 + OS17 + SystemOS17)'),
            (TAIL17_START, PART_BYTES, 'iOS 17 SHNGDATA Data store and log/export')]


def static_checks():
    if not (ROOT17_END <= BASE < REGION_LIMIT <= TAIL17_START < PART_BYTES):
        raise Bounds('Region constants are not ordered')
    if BASE % MIB or REGION_LIMIT % MIB or (FIRST * LBA) % MIB:
        raise Bounds('Region constants are not 1 MiB aligned')
    if PART_BYTES != 136901033984 or (LAST + 1) * LBA > DISK_BYTES:
        raise Bounds('Partition geometry changed')


static_checks()


def check_write(offset, length, region_end):
    """Validate one write of `length` bytes at partition offset `offset`; return its absolute byte offset on sda."""
    if not all(type(v) is int for v in (offset, length, region_end)):
        raise Bounds('Offsets must be integers')
    if length <= 0 or offset < 0:
        raise Bounds('Empty or negative write')
    if offset % MIB:
        raise Bounds(f'Write at {offset:#x} is not 1 MiB aligned')
    if region_end % MIB or not BASE < region_end <= REGION_LIMIT:
        raise Bounds(f'Region end {region_end:#x} outside (16 GiB, 32 GiB]')
    end = offset + length
    if offset < BASE or end > region_end or end > PART_BYTES:
        raise Bounds(f'Write [{offset:#x}, {end:#x}) outside [{BASE:#x}, {region_end:#x})')
    for low, high, what in protected_ranges():
        if offset < high and low < end:
            raise Bounds(f'Write [{offset:#x}, {end:#x}) intersects {what}')
    absolute = FIRST * LBA + offset
    if absolute < FIRST * LBA or absolute + length > (LAST + 1) * LBA:
        raise Bounds('Write outside GPT entry 37')
    return absolute


def align(value):
    return (value + MIB - 1) // MIB * MIB


def layout(windows, objects, base=BASE):
    """windows/objects: [(name, size, sha256hex)]. Return (entries, region_end), entries partition-relative."""
    if base != BASE:
        raise Bounds('The 27 manifest base is fixed at 16 GiB')
    entries, cursor = [], base + MIB
    for kind, items, block, flags in (('window', windows, 512, 1), ('object', objects, 4096, 3)):
        for name, size, digest in items:
            if size <= 0 or size % block or len(name.encode()) > 31 or len(bytes.fromhex(digest)) != 32:
                raise Bounds(f'Bad {kind} {name}')
            entries.append(dict(name=name, kind=kind, offset=cursor, size=size, block_size=block, flags=flags, sha256=digest))
            cursor += align(size)
    if not windows or len(windows) > 4 or len(objects) > 4 or len({e['name'] for e in entries}) != len(entries):
        raise Bounds('Manifest holds 1-4 windows, at most 4 objects, unique names')
    region_end = cursor
    if region_end > REGION_LIMIT:
        raise Bounds(f'27 root would end at {region_end / GIB:.2f} GiB, beyond 32 GiB')
    check_write(base, MIB, region_end)
    for entry in entries:
        check_write(entry['offset'], entry['size'], region_end)
    return entries, region_end


def manifest_block(entries, region_end):
    header = bytearray(4096)
    header[0:8] = b'SHNGROOT'
    struct.pack_into('<IIQ', header, 8, 2, len(entries), region_end)
    for index, e in enumerate(entries):
        struct.pack_into('<32sQQII32s40s', header, 24 + 128 * index, e['name'].encode(), e['offset'], e['size'],
                         e['block_size'], e['flags'], bytes.fromhex(e['sha256']), bytes(40))
    header[4064:4096] = hashlib.sha256(bytes(header[:4064])).digest()
    return bytes(header)


def parse_manifest(block, partition_bytes=PART_BYTES):
    """Mirror of ShengUfs RootLayout.h findRootLayout manifest checks + the X910 base rule. Raise ValueError."""
    if len(block) != 4096 or block[:8] != b'SHNGROOT':
        raise ValueError('magic')
    version, n, image_bytes = struct.unpack_from('<IIQ', block, 8)
    if not ((version == 1 and 0 < n <= 4) or (version == 2 and 0 < n <= 8)):
        raise ValueError('version/count')
    if hashlib.sha256(block[:4064]).digest() != block[4064:]:
        raise ValueError('hash')
    if not (image_bytes >= 4096 and not image_bytes & 4095 and image_bytes <= partition_bytes):
        raise ValueError('bounds')
    seen, windows = [], 0
    for index in range(n):
        raw = block[24 + 128 * index: 24 + 128 * (index + 1)]
        offset, size, bs, flags = struct.unpack_from('<QQII', raw, 32)
        window = bs == 512 and flags == 1
        obj = version == 2 and bs == 4096 and flags == 3
        if (offset & 4095 or offset < 4096 or (window and size & 511) or not size or offset >= image_bytes or
                size > image_bytes - offset or ((size + 4095) & ~4095) > image_bytes - offset):
            raise ValueError('bounds')
        if not (window or obj):
            raise ValueError('attributes')
        name = raw[:32].split(b'\0', 1)[0]
        if not name or len(name) == 32 or any(c < 0x20 or c > 0x7e for c in name):
            raise ValueError('names')
        if offset < BASE + 4096:
            raise ValueError('entry below the 27 manifest base')
        for other_name, o, s in seen:
            if other_name == name:
                raise ValueError('names')
            if offset < o + ((s + 4095) & ~4095) and o < offset + ((size + 4095) & ~4095):
                raise ValueError('overlap')
        seen.append((name, offset, size))
        windows += window
    if not windows:
        raise ValueError('attributes')
    return version, image_bytes, [(name.decode(), o, s) for name, o, s in seen]


def chunk_plan(entries, region_end):
    """Data chunks in write order: (index, entry, offset_in_object, length, absolute_byte). Manifest excluded."""
    plan, index = [], 0
    for entry in entries:
        done = 0
        while done < entry['size']:
            length = min(CHUNK, entry['size'] - done)
            plan.append((index, entry, done, length, check_write(entry['offset'] + done, length, region_end)))
            done += length
            index += 1
    return plan


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    """Check every local input and return (windows, objects, paths) for layout()."""
    windows, objects, paths = [], [], {}
    for name, path, size, digest in WINDOWS:
        if path.stat().st_size != size:
            raise SystemExit(f'{path} is not the expected {size}-byte {name} window')
        windows.append((name, size, digest))
        paths[name] = path
    pins = {name: digest for name, _, _, digest in WINDOWS}
    for name, folder in POLICIES:
        meta = json.loads((folder/'manifest.json').read_text())
        header = (folder/'manifest.header.bin').read_bytes()
        table = folder/'hashes.bin'
        key = (folder/'trusted-key.bin').read_bytes()
        verification = json.loads((folder/'verification.json').read_text())
        size = meta['block_count'] * 32
        if (header[:8] != b'VROOT01\0' or len(header) != 544 or header[56:88].hex() != pins[name] or
                meta['image_sha256'] != pins[name] or table.stat().st_size != size or
                hashlib.sha256(key).hexdigest() != OWNER_ANCHOR_SHA or header[120:152] != bytes.fromhex(OWNER_ANCHOR_SHA) or
                not verification.get('real_c_signature_and_block_verification')):
            raise SystemExit(f'{folder}: policy does not describe the pinned {name} image with the owner anchor')
        digest = sha(table.read_bytes())
        if digest != meta['hash_table_sha256'] or bytes.fromhex(digest) != header[88:120]:
            raise SystemExit(f'{table}: .vroot table differs from the signed header')
        objects.append((name + '.vroot', size, digest))
        paths[name + '.vroot'] = table
    return windows, objects, paths


def build_plan():
    windows, objects, paths = sources()
    entries, region_end = layout(windows, objects)
    block = manifest_block(entries, region_end)
    parse_manifest(block)
    for entry in entries:
        entry['source'] = str(paths[entry['name']])
        entry['absolute_byte'] = FIRST * LBA + entry['offset']
        entry['absolute_lba'] = entry['absolute_byte'] // LBA
    plan = dict(partition='ipadosroot', gpt_entry=37, first_lba=FIRST, last_lba=LAST, lba_bytes=LBA,
                partition_bytes=PART_BYTES, gpt_array_sha256=GPT_ARRAY,
                offsets_are='bytes from the start of the ipadosroot partition',
                manifest=dict(offset=BASE, partition_lba=BASE // LBA, absolute_lba=FIRST + BASE // LBA, bytes=4096,
                              written_area=MIB, version=2, count=len(entries), image_bytes=region_end,
                              image_bytes_meaning='end of the 27 region relative to the partition start',
                              sha256=sha(block)),
                region=dict(start=BASE, end=region_end, end_gib=round(region_end / GIB, 3), limit=REGION_LIMIT),
                protected=[dict(start=a, end=b, what=w) for a, b, w in protected_ranges()],
                objects=entries, chunk_bytes=CHUNK, data_chunks=len(chunk_plan(entries, region_end)),
                bytes_to_write=sum(e['size'] for e in entries) + MIB,
                hardware_tested=False)
    return plan, entries, region_end, block, paths


# ---- tablet side (never reached with --dry-run or plan) ----------------------------------------------------------

def remote():
    import x910_remote_adb
    return x910_remote_adb


def guard():
    r = remote()
    out = r.shell(f'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(blockdev --getsize64 {DISK})" = {DISK_BYTES}
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 20
dd if={DISK} bs=4096 skip=2 count=2 2>/dev/null | sha256sum
''')
    if out.split()[0] != GPT_ARRAY:
        raise SystemExit('GPT is not the verified ipadosroot layout')
    entry = r.exec_out('dd', 'if=' + DISK, 'bs=4096', 'skip=2', 'count=2')[36 * 128:37 * 128]
    name = entry[56:56 + 20].decode('utf-16le')
    if struct.unpack_from('<QQ', entry, 32) != (FIRST, LAST) or name != 'ipadosroot':
        raise SystemExit('GPT entry 37 is not ipadosroot at the planned LBAs')


def protected_checks():
    """Read-only hash points of the iOS 17 root and Data: [(label, partition offset, bytes, expected sha or None)]."""
    plan17 = json.loads((ART17/'root-plan.json').read_text())
    logged = {}
    for line in (ART17/'root-write.log').read_text().splitlines():
        part = line.split()
        if len(part) == 7 and part[1] == 'chunk':
            logged[(part[3], int(part[4][1:]))] = (int(part[5]), part[6])
    checks = [('root17-manifest', 0, 4096, ROOT17_MANIFEST_SHA)]
    for window in plan17['windows']:
        last = (window['size'] - 1) // CHUNK * CHUNK
        for label, at in (('first', 0), ('last', last)):
            length, digest = logged[(window['name'], at)]
            if length != min(CHUNK, window['size'] - at):
                raise SystemExit('iOS 17 write log does not match root-plan.json')
            checks.append((f'{window["name"]}17-{label}-chunk', window['offset'] + at, length, digest))
    checks.append(('shngdata17-header', (SHNGDATA17_LBA - FIRST) * LBA, 4096, None))
    checks.append(('partition-last-MiB', PART_BYTES - MIB, MIB, None))
    for label, offset, length, _ in checks:
        if offset < 0 or offset + length > PART_BYTES or offset % LBA:
            raise SystemExit(f'Bad protected check {label}')
        if offset < REGION_LIMIT and offset + length > BASE:
            raise SystemExit(f'Protected check {label} overlaps the 27 region')
    return checks


def dd_read(absolute, length):
    count = f'count={length // LBA}' if length % LBA == 0 else f'count={length} iflag=count_bytes'
    return f'dd if={DISK} bs={LBA} skip={absolute // LBA} {count} 2>/dev/null'


def snapshot(checks):
    script = 'set -eu\n' + ''.join(f'echo {label} $({dd_read(FIRST * LBA + offset, length)} | sha256sum | cut -d" " -f1)\n'
                                   for label, offset, length, _ in checks)
    out = dict(line.split() for line in remote().shell(script, timeout=900).splitlines() if line.strip())
    for label, _, _, expected in checks:
        if expected and out.get(label) != expected:
            raise SystemExit(f'iOS 17 {label} is not the written image ({out.get(label)} != {expected})')
    head = remote().exec_out('dd', 'if=' + DISK, 'bs=4096', f'skip={SHNGDATA17_LBA}', 'count=1')
    if head[:8] != b'SHNGDATA':
        raise SystemExit('iOS 17 SHNGDATA header magic missing')
    return out


def write_chunk(data, absolute, region_end, staging):
    offset = absolute - FIRST * LBA
    if check_write(offset, len(data), region_end) != absolute:
        raise Bounds('Absolute offset mismatch')
    digest = sha(data)
    local = staging/'chunk.bin'
    local.write_bytes(data)
    r = remote()
    subprocess.run(['adb', '-s', r.SERIAL, 'push', str(local), '/tmp/x910-root27-chunk'], check=True,
                   capture_output=True, timeout=600)
    blocks = (len(data) + MIB - 1) // MIB
    count_arg = f'count={blocks}' if len(data) % MIB == 0 else f'count={len(data)} iflag=count_bytes'
    low, high = (FIRST * LBA + BASE) // MIB, (FIRST * LBA + region_end) // MIB
    seek = absolute // MIB
    r.shell(f'''set -eu
test {seek} -ge {low} && test $(({seek} + {blocks})) -le {high}
test "$(sha256sum /tmp/x910-root27-chunk | cut -d' ' -f1)" = {digest}
dd if=/tmp/x910-root27-chunk of={DISK} bs=1048576 seek={seek} conv=notrunc,fsync 2>/dev/null
test "$(dd if={DISK} bs=1048576 skip={seek} {count_arg} 2>/dev/null | sha256sum | cut -d' ' -f1)" = {digest}
rm -f /tmp/x910-root27-chunk
''', timeout=600)
    return digest


def device_object_sha(entry):
    absolute = FIRST * LBA + entry['offset']
    count = f'count={entry["size"] // MIB}' if entry['size'] % MIB == 0 else f'count={entry["size"]} iflag=count_bytes'
    out = remote().shell(f'dd if={DISK} bs=1048576 skip={absolute // MIB} {count} 2>/dev/null | sha256sum\n', timeout=1800)
    return out.split()[0]


def logged_chunks():
    log = ART/'root27-write.log'
    found = {}
    if log.exists():
        for line in log.read_text().splitlines():
            part = line.split()
            if len(part) == 7 and part[1] == 'chunk':
                found[int(part[2])] = part[6]
    return found


def write(plan, entries, region_end, block, paths, resume_from):
    checks = protected_checks()
    guard()
    before = snapshot(checks)
    print('pre-check', json.dumps(before, indent=2), flush=True)
    chunks = chunk_plan(entries, region_end)
    if not 0 <= resume_from <= len(chunks):
        raise SystemExit('--resume-from outside the chunk list')
    previous = logged_chunks()
    if resume_from and any(i not in previous for i in range(resume_from)):
        raise SystemExit('--resume-from skips chunks that the log does not record as verified')
    log = (ART/'root27-write.log').open('a')
    stamp = lambda: datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix='x910-root27-') as folder, ThreadPoolExecutor(1) as pool:
        staging = Path(folder)
        # An interrupted or repeated run must never leave a valid 27 manifest in front of changed data.
        write_chunk(bytes(MIB), FIRST * LBA + BASE, region_end, staging)
        log.write(f'{stamp()} cleared-manifest {BASE}\n')
        handles, wholes = {}, {e['name']: hashlib.sha256() for e in entries}

        def read(item):
            _, entry, done, length, _ = item
            handle = handles.setdefault(entry['name'], open(paths[entry['name']], 'rb', buffering=16 * MIB))
            handle.seek(done)
            data = handle.read(length)
            if len(data) != length:
                raise SystemExit(f'Short read from {paths[entry["name"]]}')
            return data
        pending = pool.submit(read, chunks[0])
        for position, item in enumerate(chunks):
            index, entry, done, length, absolute = item
            data = pending.result()
            if position + 1 < len(chunks):
                pending = pool.submit(read, chunks[position + 1])
            wholes[entry['name']].update(data)
            if index < resume_from:
                if sha(data) != previous[index]:
                    raise SystemExit(f'Chunk {index} source differs from the logged verified chunk')
            else:
                digest = write_chunk(data, absolute, region_end, staging)
                log.write(f'{stamp()} chunk {index} {entry["name"]} +{done} {length} {digest}\n')
                log.flush()
            if index % 10 == 0:
                print(f'chunk {index}/{len(chunks)} {entry["name"]} {(done + length) * 100 // entry["size"]}%', flush=True)
        for handle in handles.values():
            handle.close()
    for entry in entries:
        if wholes[entry['name']].hexdigest() != entry['sha256']:
            raise SystemExit(f'{entry["name"]} source changed while writing; manifest not written')
        on_device = device_object_sha(entry)
        if on_device != entry['sha256']:
            raise SystemExit(f'{entry["name"]} on the tablet hashes {on_device}; manifest not written')
        log.write(f'{stamp()} object {entry["name"]} {entry["offset"]} {entry["size"]} {on_device}\n')
        print(f'{entry["name"]} verified whole on the tablet', flush=True)
    with tempfile.TemporaryDirectory(prefix='x910-root27-') as folder:
        write_chunk(block + bytes(MIB - len(block)), FIRST * LBA + BASE, region_end, Path(folder))
    log.write(f'{stamp()} manifest {sha(block)}\n')
    log.close()
    after = snapshot(checks)
    if after != before:
        raise SystemExit(f'Protected iOS 17 ranges changed: {before} -> {after}')
    record = dict(plan, protected_before=before, protected_after=after, protected_unchanged=True,
                  status='27 root written; every chunk, every object and the manifest verified by readback',
                  completed_utc=stamp(), serial=remote().SERIAL)
    (ART/'root27-write-record.json').write_text(json.dumps(record, indent=2) + '\n')
    print('PASS iPadOS 27 root written at 16 GiB and verified; iOS 17 ranges unchanged')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=['plan', 'write'])
    parser.add_argument('--dry-run', action='store_true', help='Print the plan only; no adb, no files written')
    parser.add_argument('--resume-from', type=int, default=0, help='Skip data chunks already verified (index from root27-write.log)')
    args = parser.parse_args()
    plan, entries, region_end, block, paths = build_plan()
    if args.dry_run:
        chunks = chunk_plan(entries, region_end)
        print(json.dumps(plan, indent=2))
        print(f'data chunks {len(chunks)} (resume from {args.resume_from}), then whole-object tablet hashes, then the manifest')
        for label, offset, length, expected in protected_checks():
            print(f'protected {label}: partition {offset:#x} +{length} expect {expected or "unchanged"}')
        print(f'estimate at the iOS 17 rate ({RATE_17 / 1e6:.1f} MB/s): {plan["bytes_to_write"] / RATE_17 / 60:.1f} min of chunks')
        print('dry run: nothing written, adb not used')
        return
    if args.action == 'plan':
        (ART/'root27-layout.json').write_text(json.dumps(plan, indent=2) + '\n')
        (ART/'manifest27-block.bin').write_bytes(block)
        print(json.dumps(plan, indent=2))
        return
    write(plan, entries, region_end, block, paths, args.resume_from)


if __name__ == '__main__':
    main()
