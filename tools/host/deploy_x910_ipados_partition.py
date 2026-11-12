"""Create the single iPadOS root partition (GPT entry 37, "ipadosroot") in the free LU0 tail after unixnuesp.

Same layout idea as UniXNU-sheng's userdata: one partition holding the SHNGROOT manifest, the unchanged OS and SystemOS
disk images and, at its end, the persistent Data store and log reserve. Only GPT metadata (and the first MiB of the new,
unallocated range) is written here; the root image is written by a separate step. Plan and commit are separate; commit
refuses any changed GPT preimage.
"""
import argparse
import base64
import binascii
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import uuid

from inspect_gpt import Capture, audit
import x910_remote_adb as remote

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'artifacts/storage-esp/x910-20261024T003122Z'
BLOCK = 4096
TOTAL = 1022839750656
DISK = '/dev/block/sda'
ESP = ('unixnuesp', 216162304, 216293375)
START = 216293376                     # first 1 MiB aligned block after the ESP
LAST = 249716479                      # last block of the last whole MiB below last_usable 249716726
SLOT = 36                             # zero-based array slot -> GPT entry 37
NAME = 'ipadosroot'
# Fixed type GUID for this port's root partition, so no OS tries to mount it as something it is not.
TYPE = '5849504f-5344-4f52-8f4f-543930313058'
UEFI_HASH = '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22'
GUARD = r'''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(blockdev --getsize64 /dev/block/sda)" = 1022839750656
test "$(cat /sys/class/block/sda/queue/logical_block_size)" = 4096
test "$(stat -f -c %T /tmp)" = tmpfs
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
if grep -Eq '^/dev/block/sda3[4-7] ' /proc/mounts; then echo MOUNTED; exit 1; fi
sha256sum /dev/block/by-name/boot
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(metadata):
    capture = Capture(TOTAL, [(m['lba']*BLOCK, m['data']) for m in metadata])
    result = audit(capture.read, TOTAL, BLOCK)
    if not result['consistent']:
        raise ValueError('Both GPTs must validate and agree')
    return result


def add_root(metadata, guid):
    before = check(metadata)['primary']
    if before['disk_guid'] != '98101b32-bbe2-4bf2-a06e-2bb33d000c20' or before['entry_count'] != 40 or before['entry_size'] != 128:
        raise ValueError('Samsung GPT identity/layout changed')
    esp = next(p for p in before['partitions'] if p['index'] == 36)
    if (esp['name'], esp['first_lba'], esp['last_lba']) != ESP:
        raise ValueError('unixnuesp is not where it was created')
    if START % 256 or (LAST + 1) % 256 or START <= esp['last_lba'] or LAST > before['last_usable'] or LAST >= 1 << 32:
        raise ValueError('Root geometry is outside the aligned free tail or the READ(10) range')
    if any(p['first_lba'] <= LAST and START <= p['last_lba'] for p in before['partitions']):
        raise ValueError('Root partition overlaps an existing partition')
    if any(p['name'] == NAME for p in before['partitions']):
        raise ValueError('A root partition already exists')
    arrays = {}
    for m in metadata:
        if not m['name'].endswith('array'):
            continue
        data = bytearray(m['data'])
        offset = SLOT*128
        if data[offset:offset+128] != bytes(128):
            raise ValueError('GPT slot 37 is not empty')
        entry = bytearray(128)
        entry[:16] = uuid.UUID(TYPE).bytes_le
        entry[16:32] = uuid.UUID(guid).bytes_le
        struct.pack_into('<QQQ', entry, 32, START, LAST, 0)
        name = NAME.encode('utf-16le')
        entry[56:56+len(name)] = name
        data[offset:offset+128] = entry
        arrays[m['name'].split('-')[0]] = bytes(data)
    changed = []
    for m in metadata:
        side = m['name'].split('-')[0]
        if m['name'].endswith('array'):
            data = arrays[side]
            allowed = set(range(SLOT*128, (SLOT+1)*128))
        else:
            data = bytearray(m['data'])
            struct.pack_into('<I', data, 88, binascii.crc32(arrays[side][:40*128]) & 0xffffffff)
            struct.pack_into('<I', data, 16, 0)
            length = struct.unpack_from('<I', data, 12)[0]
            struct.pack_into('<I', data, 16, binascii.crc32(data[:length]) & 0xffffffff)
            data = bytes(data)
            allowed = set(range(16, 20)) | set(range(88, 92))
        if any(i not in allowed for i, (a, b) in enumerate(zip(m['data'], data)) if a != b):
            raise ValueError('GPT edit exceeded byte allowlist')
        changed.append({**m, 'data': data})
    after = check(changed)['primary']['partitions']
    if after[:-1] != before['partitions'] or (after[-1]['index'], after[-1]['name']) != (37, NAME):
        raise ValueError('An existing partition changed')
    return changed


def capture():
    plan = json.loads((BASE/'record.json').read_text())
    result = []
    for m in plan['metadata']:
        size = m['blocks']*BLOCK
        data = remote.exec_out('dd', 'if='+DISK, 'bs=4096', 'skip='+str(m['lba']), 'count='+str(m['blocks']))
        if len(data) != size:
            raise RuntimeError('Truncated remote GPT read')
        result.append({'name': m['name'], 'lba': m['lba'], 'data': data})
    check(result)
    return result


def guard():
    if remote.shell(GUARD).split()[-2] != UEFI_HASH:
        raise RuntimeError('The expected UEFI v26 boot is not installed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'commit'])
    parser.add_argument('--record', type=Path)
    args = parser.parse_args()
    guard()
    current = capture()
    if args.action == 'plan':
        for m in current:
            if m['data'] != (BASE/(m['name']+'.after.bin')).read_bytes():
                raise RuntimeError('Current GPT differs from the post-ESP baseline')
        folder = ROOT/'artifacts/storage-ipados-root'/datetime.now(timezone.utc).strftime('x910-%Y%m%dT%H%M%SZ')
        folder.mkdir(parents=True, exist_ok=False)
        guid = str(uuid.uuid4())
        expected = add_root(current, guid)
        metadata = []
        for old, new in zip(current, expected):
            (folder/(old['name']+'.before.bin')).write_bytes(old['data'])
            (folder/(old['name']+'.after.bin')).write_bytes(new['data'])
            metadata.append({'name': old['name'], 'lba': old['lba'], 'blocks': len(old['data'])//BLOCK,
                             'before_sha256': sha(old['data']), 'after_sha256': sha(new['data'])})
        record = {'status': 'planned; nothing written', 'host': remote.HOST, 'serial': remote.SERIAL,
                  'name': NAME, 'type_guid': TYPE, 'unique_guid': guid, 'first_lba': START, 'last_lba': LAST,
                  'bytes': (LAST-START+1)*BLOCK, 'metadata': metadata, 'data_written': False}
        (folder/'record.json').write_text(json.dumps(record, indent=2)+'\n')
        (folder/'gpt-expected.json').write_text(json.dumps(check(expected), indent=2)+'\n')
        print(json.dumps({'record': str(folder/'record.json'), **record}, indent=2))
        return
    if args.record is None:
        parser.error('commit requires --record')
    record = json.loads(args.record.read_text())
    folder = args.record.parent
    if record['status'] != 'planned; nothing written' or record['host'] != remote.HOST or record['serial'] != remote.SERIAL:
        raise RuntimeError('Record is not an unused plan for this exact tablet/host')
    expected = add_root(current, record['unique_guid'])
    for old, new, m in zip(current, expected, record['metadata']):
        if (m['name'], m['lba'], m['blocks']) != (old['name'], old['lba'], len(old['data'])//BLOCK):
            raise RuntimeError('GPT metadata write geometry changed')
        if sha(old['data']) != m['before_sha256'] or sha(new['data']) != m['after_sha256']:
            raise RuntimeError('GPT preimage or expected edit changed after planning')
    staging = '/tmp/x910-root-gpt'
    remote.shell('set -eu\nmkdir -p '+staging+'\n')
    for m in expected:
        encoded = base64.b64encode(m['data']).decode()
        remote.shell("set -eu\nprintf '%s' '"+encoded+"' | base64 -d > "+staging+'/'+m['name']+'.bin\n')
    guard()
    script = 'set -eu\n'
    for m in record['metadata']:
        script += f'test "$(dd if={DISK} bs=4096 skip={m["lba"]} count={m["blocks"]} 2>/dev/null | sha256sum | cut -d\' \' -f1)" = {m["before_sha256"]}\n'
        script += f'test "$(sha256sum {staging}/{m["name"]}.bin | cut -d\' \' -f1)" = {m["after_sha256"]}\n'
    # Clear the first MiB of the new (unallocated) range so no stale bytes look like a manifest.
    script += f'dd if=/dev/zero of={DISK} bs=1048576 seek={START//256} count=1 conv=notrunc\nsync\n'
    for name in ('backup-array', 'backup-header', 'primary-array', 'primary-header'):
        m = next(x for x in record['metadata'] if x['name'] == name)
        script += f'dd if={staging}/{name}.bin of={DISK} bs=4096 seek={m["lba"]} count={m["blocks"]} conv=notrunc\nsync\n'
        script += f'test "$(dd if={DISK} bs=4096 skip={m["lba"]} count={m["blocks"]} 2>/dev/null | sha256sum | cut -d\' \' -f1)" = {m["after_sha256"]}\n'
    script += 'echo "PASS both GPTs written and verified"\n'
    (folder/'write-gpt.sh').write_text(script)
    record['status'] = 'GPT write starting'
    args.record.write_text(json.dumps(record, indent=2)+'\n')
    (folder/'write-gpt.log').write_text(remote.shell(script, timeout=240))
    actual = capture()
    if any(a['data'] != e['data'] for a, e in zip(actual, expected)):
        raise RuntimeError('Post-write GPT mismatch; do not reboot')
    (folder/'gpt-after.json').write_text(json.dumps(check(actual), indent=2)+'\n')
    record['status'] = 'ipadosroot GPT entry deployed and verified; root image not written'
    record['completed_utc'] = datetime.now(timezone.utc).isoformat()
    args.record.write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
