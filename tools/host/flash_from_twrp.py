#!/usr/bin/env python3
"""Verify boot preimage, then flash only explicitly selected SM-X910 boot.

register-without-backup is only for an owner's explicit request to omit backup.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SIZE = 100663296
import os
# Candidate selection: v26 by default; X910_FLASH_SOURCE/X910_FLASH_SHA select an explicitly built later image.
SOURCE = Path(os.environ.get('X910_FLASH_SOURCE', ROOT/'artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261023-v26-quiet-storage-boot.img'))
SOURCE_SHA = os.environ.get('X910_FLASH_SHA', '4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22')
TARGET = '/dev/block/by-name/boot'

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1048576), b''): h.update(part)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['backup', 'register-existing-backup', 'register-without-backup', 'flash'])
    parser.add_argument('--serial', required=True)
    parser.add_argument('--record', type=Path)
    parser.add_argument('--backup', type=Path, help='already existing full boot backup; never copied')
    args = parser.parse_args()

    def adb(*command):
        result = subprocess.run(['adb', '-s', args.serial, *command], check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
        return result.stdout.strip()

    def shell(command): return adb('shell', command)
    def remote_sha(path): return shell('sha256sum '+shlex.quote(path)).split()[0]
    def identity():
        if adb('get-state') != 'recovery': raise RuntimeError('selected device is not in recovery')
        twrp = shell('getprop ro.twrp.version')
        tokens = shell('cat /proc/cmdline').split()
        if not twrp or 'androidboot.em.model=SM-X910' not in tokens:
            raise RuntimeError('TWRP / SM-X910 bootloader identity mismatch')
        firmware = shell('getprop ro.boot.bootloader')
        if firmware != 'X910XXS5CYG1': raise RuntimeError('firmware reference changed: '+firmware)
        if int(shell('blockdev --getsize64 '+TARGET)) != SIZE: raise RuntimeError('boot size mismatch')
        if shell('stat -f -c %T /tmp') != 'tmpfs': raise RuntimeError('/tmp must be RAM-backed')
        return {'twrp':twrp,'firmware':firmware,'model':'SM-X910',
                'resolved_boot':shell('readlink -f '+TARGET),
                'battery_percent':shell('cat /sys/class/power_supply/battery/capacity'),
                'battery_status':shell('cat /sys/class/power_supply/battery/status')}

    if SOURCE.stat().st_size != SIZE or digest(SOURCE) != SOURCE_SHA:
        raise RuntimeError('candidate size/hash mismatch')
    live = identity()
    if args.action == 'register-without-backup':
        before = remote_sha(TARGET)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        folder = ROOT/'artifacts/flashes'/('sm-x910-'+stamp)
        folder.mkdir(parents=True, exist_ok=False)
        remote = '/tmp/x910-uefi-'+stamp
        shell('mkdir '+shlex.quote(remote))
        record = {'created_utc':stamp, 'serial':args.serial, 'identity':live,
                  'target':TARGET, 'partition_bytes':SIZE, 'backup':None,
                  'preimage_sha256':before, 'source':str(SOURCE), 'source_sha256':SOURCE_SHA,
                  'remote_staging':remote, 'backup_created':False, 'backup_waived_by_owner':True,
                  'status':'boot preimage registered; owner requested no backup; not flashed'}
        path = folder/'record.json'
        path.write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps({'record':str(path),'current_boot_sha256':before,
                          'backup_created':False,'status':record['status']},indent=2))
        return
    if args.action == 'register-existing-backup':
        if args.backup is None: parser.error('register-existing-backup requires --backup')
        backup = args.backup.resolve(strict=True)
        before = remote_sha(TARGET)
        if backup.stat().st_size != SIZE or digest(backup) != before:
            raise RuntimeError('existing backup does not match the current full boot partition')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        folder = ROOT/'artifacts/flashes'/('sm-x910-'+stamp)
        folder.mkdir(parents=True,exist_ok=False)
        remote = '/tmp/x910-uefi-'+stamp
        shell('mkdir '+shlex.quote(remote))
        record = {'created_utc':stamp,'serial':args.serial,'identity':live,
                  'target':TARGET,'partition_bytes':SIZE,'backup':str(backup),
                  'backup_sha256':before,'source':str(SOURCE),'source_sha256':SOURCE_SHA,
                  'remote_staging':remote,'backup_created':False,
                  'status':'existing backup verified; no backup copy created; not flashed'}
        path = folder/'record.json'
        path.write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps({'record':str(path),'backup':str(backup),'current_boot_sha256':before,
                          'backup_created':False,'status':record['status']},indent=2))
        return
    if args.action == 'backup':
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        folder = ROOT/'backups'/('sm-x910-boot-before-uefi-'+stamp)
        folder.mkdir(parents=True, exist_ok=False)
        remote = '/tmp/x910-uefi-'+stamp
        shell('mkdir '+shlex.quote(remote))
        before = remote_sha(TARGET)
        shell('dd if='+TARGET+' of='+remote+'/boot-before.img bs=4194304')
        if remote_sha(remote+'/boot-before.img') != before or remote_sha(TARGET) != before:
            raise RuntimeError('device backup hash or boot changed during capture')
        backup = folder/'boot-before.img'
        adb('pull', remote+'/boot-before.img', str(backup))
        if backup.stat().st_size != SIZE or digest(backup) != before:
            raise RuntimeError('PC backup does not match device')
        record = {'created_utc':stamp,'serial':args.serial,'identity':live,
                  'target':TARGET,'partition_bytes':SIZE,'backup':str(backup),
                  'backup_sha256':before,'source':str(SOURCE),'source_sha256':SOURCE_SHA,
                  'remote_staging':remote,'status':'backup-verified; not flashed'}
        path = folder/'record.json'
        path.write_text(json.dumps(record,indent=2)+'\n')
        (folder/'SHA256SUMS').write_text(before+'  boot-before.img\n')
        print(json.dumps({'record':str(path),'backup_sha256':before,'bytes':SIZE,'status':record['status']},indent=2))
        return

    if args.record is None: parser.error('flash requires the verified backup --record')
    record = json.loads(args.record.read_text())
    if record['source_sha256'] != SOURCE_SHA:
        raise RuntimeError('flash record belongs to a different candidate; register current state again')
    backup = Path(record['backup']) if record.get('backup') else None
    if backup is None and record.get('backup_waived_by_owner') is not True:
        raise RuntimeError('No verified backup and no explicit owner waiver recorded')
    before_sha = record.get('preimage_sha256', record.get('backup_sha256'))
    if record['serial'] != args.serial or record['target'] != TARGET:
        raise RuntimeError('backup record belongs to another device or target')
    if live['resolved_boot'] != record['identity']['resolved_boot']:
        raise RuntimeError('boot target mapping changed since backup')
    if backup is not None and (backup.stat().st_size != SIZE or digest(backup) != record['backup_sha256']):
        raise RuntimeError('verified backup missing or changed')
    if remote_sha(TARGET) != before_sha:
        raise RuntimeError('current boot changed since backup; capture again')
    remote = record['remote_staging']
    staged = remote+'/candidate-boot.img'
    adb('push', str(SOURCE), staged)
    if remote_sha(staged) != SOURCE_SHA: raise RuntimeError('staged image mismatch')
    # Repeat guards inside the same device shell immediately before the write.
    script = f'''#!/system/bin/sh
set -eu
test -n "$(getprop ro.twrp.version)"
case " $(cat /proc/cmdline) " in *" androidboot.em.model=SM-X910 "*) ;; *) exit 61 ;; esac
test "$(getprop ro.boot.bootloader)" = X910XXS5CYG1
test "$(readlink -f {TARGET})" = {shlex.quote(live['resolved_boot'])}
test "$(blockdev --getsize64 {TARGET})" = {SIZE}
test "$(stat -f -c %T {shlex.quote(remote)})" = tmpfs
test "$(stat -c %s {shlex.quote(staged)})" = {SIZE}
test "$(sha256sum {shlex.quote(staged)} | cut -d' ' -f1)" = {SOURCE_SHA}
test "$(sha256sum {TARGET} | cut -d' ' -f1)" = {before_sha}
dd if={shlex.quote(staged)} of={TARGET} bs=4194304 conv=fsync
sync
sha256sum {TARGET}
'''
    local_script = args.record.parent/'flash-boot.sh'
    local_script.write_bytes(script.encode())
    adb('push', str(local_script), remote+'/flash-boot.sh')
    record['status'] = 'write-starting'
    args.record.write_text(json.dumps(record,indent=2)+'\n')
    output = shell('sh '+shlex.quote(remote+'/flash-boot.sh'))
    (args.record.parent/'flash-output.txt').write_text(output+'\n')
    readback = remote_sha(TARGET)
    if readback != SOURCE_SHA:
        record['status'] = 'readback-mismatch; do not reboot'
        args.record.write_text(json.dumps(record,indent=2)+'\n')
        raise RuntimeError('full boot readback mismatch: '+readback)
    record.update(status='flashed; full readback verified; left in TWRP',readback_sha256=readback,
                  flashed_utc=datetime.now(timezone.utc).isoformat())
    args.record.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'status':record['status'],'backup':str(backup) if backup else None,'readback_sha256':readback},indent=2))

if __name__ == '__main__': main()
