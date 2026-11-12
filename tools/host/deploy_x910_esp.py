"""Create only the pinned 512 MiB ESP in the released X910 tail via MSI/ADB.

Plan and commit are separate. The commit refuses any changed GPT preimage,
formats no existing partition and verifies the FAT image before publishing GPT.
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
BASE = ROOT/'artifacts/storage-resize/x910-20261023-128gib'
BLOCK = 4096
TOTAL = 1022839750656
START = 216162304
COUNT = 131072
LAST = START+COUNT-1
DISK = '/dev/block/sda'
ESP_TYPE = 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
BOOT_HASH = 'd94fd6125cbfc428a6dfc7060208d8121d57f33f03f612bc8f5330e9ead271e9'
UEFI_HASH = '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22'
UEFI = ROOT/'artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261023-v26-quiet-storage-boot.img'
IMAGE = ROOT/'artifacts/esp/X910-UFS-test-ESP-FAT32.img'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(metadata):
    capture = Capture(TOTAL, [(m['lba']*BLOCK, m['data']) for m in metadata])
    result = audit(capture.read, TOTAL, BLOCK)
    if not result['consistent']:
        raise ValueError('Both Samsung GPTs must validate and agree')
    return result


def add_esp(metadata, guid):
    before = check(metadata)['primary']
    if before['disk_guid'] != '98101b32-bbe2-4bf2-a06e-2bb33d000c20' or before['entry_count'] != 40 or before['entry_size'] != 128:
        raise ValueError('Samsung GPT identity/layout changed')
    linux = next(p for p in before['partitions'] if p['index'] == 35)
    if (linux['name'], linux['first_lba'], linux['last_lba']) != ('linuxroot', 102062080, 216162294):
        raise ValueError('The smaller linuxroot must already exist')
    if START <= linux['last_lba'] or LAST > before['last_usable'] or START % 256:
        raise ValueError('ESP geometry is outside the aligned free tail')
    if any(p['first_lba'] <= LAST and START <= p['last_lba'] for p in before['partitions']):
        raise ValueError('ESP overlaps an existing partition')
    if any(p['type_guid'] == ESP_TYPE for p in before['partitions']):
        raise ValueError('An ESP already exists; do not create a second one')
    arrays = {}
    for m in metadata:
        if not m['name'].endswith('array'):
            continue
        data = bytearray(m['data'])
        offset = 35*128
        if data[offset:offset+128] != bytes(128):
            raise ValueError('GPT slot 36 is not empty')
        entry = bytearray(128)
        entry[:16] = uuid.UUID(ESP_TYPE).bytes_le
        entry[16:32] = uuid.UUID(guid).bytes_le
        struct.pack_into('<QQQ', entry, 32, START, LAST, 0)
        name = 'unixnuesp'.encode('utf-16le')
        entry[56:56+len(name)] = name
        data[offset:offset+128] = entry
        arrays[m['name'].split('-')[0]] = bytes(data)
    changed = []
    for m in metadata:
        side = m['name'].split('-')[0]
        if m['name'].endswith('array'):
            data = arrays[side]
            allowed = set(range(35*128, 36*128))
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
    if after[:-1] != before['partitions'] or after[-1]['index'] != 36:
        raise ValueError('An existing partition changed')
    return changed


def capture():
    plan = json.loads((BASE/'plan.json').read_text())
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
    output = remote.shell('''set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(blockdev --getsize64 /dev/block/sda)" = 1022839750656
test "$(cat /sys/class/block/sda/queue/logical_block_size)" = 4096
test "$(blockdev --getsize64 /dev/block/by-name/linuxroot)" = 467354480640
test "$(stat -f -c %T /tmp)" = tmpfs
test "$(cat /sys/class/power_supply/battery/capacity)" -ge 25
sha256sum /dev/block/by-name/boot
''')
    if output.split()[0] != BOOT_HASH:
        raise RuntimeError('The expected saved Ubuntu boot is not installed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'commit'])
    parser.add_argument('--record', type=Path)
    args = parser.parse_args()
    guard()
    manifest = json.loads((ROOT/'artifacts/esp/manifest.json').read_text())
    if IMAGE.stat().st_size != COUNT*BLOCK or sha(IMAGE.read_bytes()) != manifest['image_sha256']:
        raise RuntimeError('FAT image size/hash mismatch')
    if UEFI.stat().st_size != 100663296 or sha(UEFI.read_bytes()) != UEFI_HASH:
        raise RuntimeError('Pinned UEFI image mismatch')
    backup = ROOT/'backups/sm-x910-boot-before-uefi-20261022T181202Z/boot-before.img'
    if backup.stat().st_size != 100663296 or sha(backup.read_bytes()) != BOOT_HASH:
        raise RuntimeError('Existing original Ubuntu boot backup is unavailable')
    current = capture()
    if args.action == 'plan':
        for m in current:
            if m['data'] != (BASE/(m['name']+'.after.bin')).read_bytes():
                raise RuntimeError('Current GPT differs from the post-shrink baseline')
        folder = ROOT/'artifacts/storage-esp'/datetime.now(timezone.utc).strftime('x910-%Y%m%dT%H%M%SZ')
        folder.mkdir(parents=True, exist_ok=False)
        guid = str(uuid.uuid4())
        expected = add_esp(current, guid)
        metadata = []
        for old, new in zip(current, expected):
            (folder/(old['name']+'.before.bin')).write_bytes(old['data'])
            (folder/(old['name']+'.after.bin')).write_bytes(new['data'])
            metadata.append({'name': old['name'], 'lba': old['lba'], 'blocks': len(old['data'])//BLOCK,
                             'before_sha256': sha(old['data']), 'after_sha256': sha(new['data'])})
        record = {'status': 'planned; nothing written', 'host': remote.HOST, 'serial': remote.SERIAL,
                  'esp_guid': guid, 'esp_first_lba': START, 'esp_last_lba': LAST,
                  'esp_bytes': COUNT*BLOCK, 'metadata': metadata,
                  'fat_sha256': manifest['image_sha256'], 'uefi_sha256': UEFI_HASH,
                  'existing_ubuntu_boot_backup': str(backup), 'ubuntu_boot_sha256': BOOT_HASH,
                  'new_data_backup_created': False}
        (folder/'record.json').write_text(json.dumps(record, indent=2)+'\n')
        print(json.dumps({'record': str(folder/'record.json'), **record}, indent=2))
        return
    if args.record is None:
        parser.error('commit requires --record')
    record = json.loads(args.record.read_text())
    folder = args.record.parent
    if record['status'] != 'planned; nothing written' or record['host'] != remote.HOST or record['serial'] != remote.SERIAL:
        raise RuntimeError('Record is not an unused plan for this exact tablet/host')
    if record['fat_sha256'] != manifest['image_sha256'] or record['uefi_sha256'] != UEFI_HASH:
        raise RuntimeError('Payload changed after planning')
    expected = add_esp(current, record['esp_guid'])
    if len(record['metadata']) != len(current):
        raise RuntimeError('GPT metadata record count changed')
    for old, new, m in zip(current, expected, record['metadata']):
        if (m['name'], m['lba'], m['blocks']) != (old['name'], old['lba'], len(old['data'])//BLOCK):
            raise RuntimeError('GPT metadata write geometry changed')
        if sha(old['data']) != m['before_sha256'] or sha(new['data']) != m['after_sha256']:
            raise RuntimeError('GPT preimage or expected edit changed after planning')
    staging = '/tmp/x910-esp-stage'
    remote.shell('set -eu\nmkdir -p '+staging+'\n')
    remote.stage_gzip(IMAGE, staging+'/esp.img', folder)
    remote.stage_gzip(UEFI, staging+'/uefi.img', folder)
    for m in expected:
        encoded = base64.b64encode(m['data']).decode()
        remote.shell("set -eu\nprintf '%s' '"+encoded+"' | base64 -d > "+staging+'/'+m['name']+'.bin\n')
    guard()
    for now, m in zip(capture(), record['metadata']):
        if sha(now['data']) != m['before_sha256']:
            raise RuntimeError('GPT changed while staging')
    script = 'set -eu\n'
    for m in record['metadata']:
        script += f'test "$(dd if={DISK} bs=4096 skip={m["lba"]} count={m["blocks"]} 2>/dev/null | sha256sum | cut -d\' \' -f1)" = {m["before_sha256"]}\n'
    script += f'test "$(sha256sum {staging}/esp.img | cut -d\' \' -f1)" = {record["fat_sha256"]}\n'
    script += f'dd if={staging}/esp.img of={DISK} bs=1048576 seek={START//256} count=512 conv=notrunc\nsync\n'
    script += f'test "$(dd if={DISK} bs=1048576 skip={START//256} count=512 2>/dev/null | sha256sum | cut -d\' \' -f1)" = {record["fat_sha256"]}\n'
    for name in ('backup-array', 'backup-header', 'primary-array', 'primary-header'):
        m = next(x for x in record['metadata'] if x['name'] == name)
        script += f'dd if={staging}/{name}.bin of={DISK} bs=4096 seek={m["lba"]} count={m["blocks"]} conv=notrunc\nsync\n'
        script += f'test "$(dd if={DISK} bs=4096 skip={m["lba"]} count={m["blocks"]} 2>/dev/null | sha256sum | cut -d\' \' -f1)" = {m["after_sha256"]}\n'
    script += 'echo "PASS FAT image and both GPTs written and verified"\n'
    (folder/'write-esp.sh').write_text(script)
    record['status'] = 'ESP write starting'
    args.record.write_text(json.dumps(record, indent=2)+'\n')
    (folder/'write-esp.log').write_text(remote.shell(script, timeout=240))
    actual = capture()
    if any(a['data'] != e['data'] for a, e in zip(actual, expected)):
        raise RuntimeError('Post-write GPT mismatch; do not reboot')
    (folder/'gpt-after.json').write_text(json.dumps(check(actual), indent=2)+'\n')
    record['status'] = 'ESP deployed and verified; boot not yet written'
    args.record.write_text(json.dumps(record, indent=2)+'\n')
    script = f'''set -eu
test "$(sha256sum /dev/block/by-name/boot | cut -d' ' -f1)" = {BOOT_HASH}
test "$(sha256sum {staging}/uefi.img | cut -d' ' -f1)" = {UEFI_HASH}
test "$(blockdev --getsize64 /dev/block/by-name/boot)" = 100663296
dd if={staging}/uefi.img of=/dev/block/by-name/boot bs=1048576 conv=fsync
sync
test "$(sha256sum /dev/block/by-name/boot | cut -d' ' -f1)" = {UEFI_HASH}
echo 'PASS UEFI boot complete readback'
'''
    (folder/'write-boot.sh').write_text(script)
    (folder/'write-boot.log').write_text(remote.shell(script))
    record['status'] = 'ESP and UEFI boot deployed; complete readbacks verified; left in TWRP'
    record['completed_utc'] = datetime.now(timezone.utc).isoformat()
    args.record.write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
