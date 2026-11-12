#!/usr/bin/env python3
"""Pinned SM-X910 GPT endpoint change, only after the ext4 shrink is verified.

plan: capture GPT metadata only and generate exact expected writes.
commit: require the smaller clean ext4, then update backup GPT before primary.
verify: compare every GPT metadata byte against the expected result.
No filesystem/data/boot backup and no filesystem resizing are performed here.
"""
import argparse
import binascii
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import uuid
from inspect_gpt import Capture,audit

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/storage-resize/x910-20261023-128gib'
BLOCK=4096
START=102062080
OLD_LAST=249716726
NEW_LAST=OLD_LAST-(128*1024**3//BLOCK)
NEW_BLOCKS=NEW_LAST-START+1
FS_UUID='edae30ff-d58c-4aa0-b238-fc97a8ac419a'
PART_UUID='aaa88b22-4fb5-438b-9d66-b57eea06a295'
DISK_UUID='98101b32-bbe2-4bf2-a06e-2bb33d000c20'

def sha(data):return hashlib.sha256(data).hexdigest()

def decode_header(data):
    if len(data)!=BLOCK or data[:8]!=b'EFI PART':raise ValueError('GPT header mismatch')
    return {'lba':struct.unpack_from('<Q',data,24)[0],
            'array_lba':struct.unpack_from('<Q',data,72)[0],
            'count':struct.unpack_from('<I',data,80)[0],
            'entry_size':struct.unpack_from('<I',data,84)[0]}

def evaluate(total,metadata):
    capture=Capture(total,[(m['lba']*BLOCK,m['data']) for m in metadata])
    result=audit(capture.read,total,BLOCK)
    if not result['consistent']:raise ValueError('GPT copies do not validate/agree')
    return result

def patch_metadata(total,metadata):
    before=evaluate(total,metadata)
    primary=before['primary']
    if primary['disk_guid']!=DISK_UUID or primary['entry_count']!=40 or primary['entry_size']!=128:
        raise ValueError('unexpected Samsung GPT identity/layout')
    parts=primary['partitions']
    part=next(p for p in parts if p['index']==35)
    if part['name']!='linuxroot' or part['unique_guid']!=PART_UUID or part['first_lba']!=START or part['last_lba']!=OLD_LAST:
        raise ValueError('linuxroot preimage does not match the authorized partition')
    if any(p['last_lba']>OLD_LAST for p in parts):raise ValueError('linuxroot is not the last partition')
    result=[]
    headers={m['name']:decode_header(m['data']) for m in metadata if m['name'].endswith('header')}
    arrays={}
    for side in ['primary','backup']:
        m=next(x for x in metadata if x['name']==side+'-array')
        header=headers[side+'-header']
        if m['lba']!=header['array_lba'] or len(m['data'])!=2*BLOCK:raise ValueError('array layout mismatch')
        raw=bytearray(m['data'])
        if struct.unpack_from('<QQ',raw,34*128+32)!=(START,OLD_LAST):raise ValueError('raw partition bounds mismatch')
        struct.pack_into('<Q',raw,34*128+40,NEW_LAST)
        arrays[side]=bytes(raw)
    for m in metadata:
        side=m['name'].split('-')[0]
        if m['name'].endswith('array'):data=arrays[side]
        else:
            raw=bytearray(m['data'])
            struct.pack_into('<I',raw,88,binascii.crc32(arrays[side][:40*128])&0xffffffff)
            struct.pack_into('<I',raw,16,0)
            length=struct.unpack_from('<I',raw,12)[0]
            struct.pack_into('<I',raw,16,binascii.crc32(raw[:length])&0xffffffff)
            data=bytes(raw)
        result.append({**m,'data':data})
    after=evaluate(total,result)
    expected=[{**p,'last_lba':NEW_LAST} if p['index']==35 else p for p in parts]
    if after['primary']['partitions']!=expected:raise ValueError('unexpected partition change')
    # Byte-level allowlist: one endpoint in each array; only two CRCs in headers.
    for old,new in zip(metadata,result):
        allowed=set(range(34*128+40,34*128+48)) if old['name'].endswith('array') else set(range(16,20))|set(range(88,92))
        if any(i not in allowed for i,(a,b) in enumerate(zip(old['data'],new['data'])) if a!=b):
            raise ValueError('unexpected GPT byte change')
    return result

class Device:
    def adb(self,*args):return subprocess.check_output(['adb','-s',__import__('os').environ['X910_ADB_SERIAL'],*args],stderr=subprocess.PIPE,timeout=90)
    def shell(self,cmd):return self.adb('shell',cmd).decode().strip()
    def guard(self):
        if self.adb('get-state').strip()!=b'recovery' or not self.shell('getprop ro.twrp.version'):
            raise RuntimeError('TWRP required')
        if 'androidboot.em.model=SM-X910' not in self.shell('cat /proc/cmdline').split() or self.shell('getprop ro.boot.bootloader')!='X910XXS5CYG1':
            raise RuntimeError('device identity mismatch')
        if self.shell('readlink -f /dev/block/by-name/linuxroot')!='/dev/block/sda35':raise RuntimeError('partition alias changed')
        dev=self.shell('cat /sys/class/block/sda35/dev')
        if any(line.split()[2]==dev for line in self.shell('cat /proc/self/mountinfo').splitlines()):
            raise RuntimeError('linuxroot is mounted')
        if self.shell('ls /sys/class/block/sda35/holders'):raise RuntimeError('linuxroot has holders')
        if int(self.shell('cat /sys/class/power_supply/battery/capacity'))<30:raise RuntimeError('battery below 30 percent')
        if self.shell('stat -f -c %T /tmp')!='tmpfs':raise RuntimeError('temporary directory is not RAM')
        if int(self.shell('cat /sys/class/block/sda/queue/logical_block_size'))!=BLOCK:raise RuntimeError('sector size changed')
    def read(self,lba,count):
        raw=self.adb('exec-out',f'dd if=/dev/block/sda bs={BLOCK} skip={lba} count={count} 2>/dev/null')
        if len(raw)!=count*BLOCK:raise RuntimeError('truncated metadata read')
        return raw
    def metadata(self):
        total=int(self.shell('blockdev --getsize64 /dev/block/sda'))
        result=[]
        for side,lba in [('primary',1),('backup',total//BLOCK-1)]:
            raw=self.read(lba,1);header=decode_header(raw)
            if header['count']!=40 or header['entry_size']!=128:raise RuntimeError('unexpected GPT dimensions')
            result.extend([{'name':side+'-header','lba':lba,'data':raw},
                           {'name':side+'-array','lba':header['array_lba'],'data':self.read(header['array_lba'],2)}])
        return total,result
    def filesystem(self):
        text=self.shell('tune2fs -l /dev/block/by-name/linuxroot')
        fields=dict(line.split(':',1) for line in text.splitlines() if ':' in line)
        fields={k.strip():v.strip() for k,v in fields.items()}
        if fields['Filesystem UUID']!=FS_UUID or int(fields['Block size'])!=BLOCK or fields['Filesystem state']!='clean':
            raise RuntimeError('filesystem identity, block size or state mismatch')
        return fields,text

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['plan','commit','verify'])
    args=parser.parse_args();device=Device();device.guard()
    total,current=device.metadata();fields,superblock=device.filesystem()
    if args.action=='plan':
        if (OUT/'plan.json').exists():raise RuntimeError('plan already exists')
        if int(fields['Block count'])!=OLD_LAST-START+1:raise RuntimeError('unexpected original filesystem size')
        after=patch_metadata(total,current)
        OUT.mkdir(parents=True,exist_ok=True)
        plan={'status':'planned; GPT metadata only recorded; no GPT writes',
              'data_backup_created':False,'serial':__import__('os').environ['X910_ADB_SERIAL'],'total_bytes':total,
              'start_lba':START,'old_last_lba':OLD_LAST,'new_last_lba':NEW_LAST,
              'target_fs_blocks':NEW_BLOCKS,'freed_bytes':(OLD_LAST-NEW_LAST)*BLOCK,'metadata':[],
              'boot_sha256_before':device.shell('sha256sum /dev/block/by-name/boot').split()[0]}
        for before,expected in zip(current,after):
            name=before['name']
            (OUT/(name+'.before.bin')).write_bytes(before['data']);(OUT/(name+'.after.bin')).write_bytes(expected['data'])
            plan['metadata'].append({'name':name,'lba':before['lba'],'blocks':len(before['data'])//BLOCK,
                                     'before_sha256':sha(before['data']),'after_sha256':sha(expected['data'])})
        (OUT/'superblock-before.txt').write_text(superblock+'\n')
        (OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
        print(json.dumps({k:v for k,v in plan.items() if k!='metadata'},indent=2));return
    plan=json.loads((OUT/'plan.json').read_text())
    if total!=plan['total_bytes'] or int(fields['Block count'])!=NEW_BLOCKS:raise RuntimeError('smaller clean filesystem not verified')
    if device.shell('sha256sum /dev/block/by-name/boot').split()[0]!=plan['boot_sha256_before']:raise RuntimeError('boot unexpectedly changed')
    byname={m['name']:m for m in current}
    expected=[]
    for m in plan['metadata']:
        data=(OUT/(m['name']+'.after.bin')).read_bytes()
        if sha(data)!=m['after_sha256']:raise RuntimeError('expected metadata file changed')
        expected.append({'name':m['name'],'lba':m['lba'],'data':data})
    evaluate(total,expected)
    if args.action=='commit':
        # Re-derive and verify the expected GPT from live preimage immediately
        # before any write, rather than trusting editable JSON geometry.
        derived=patch_metadata(total,current)
        if derived!=expected:raise RuntimeError('plan does not match live GPT transformation')
        for m in plan['metadata']:
            if sha(byname[m['name']]['data'])!=m['before_sha256']:raise RuntimeError('GPT preimage changed')
        order=['backup-array','backup-header','primary-array','primary-header']
        plan['status']='committing GPT after filesystem shrink';plan['written']=[]
        (OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
        for name in order:
            m=next(x for x in plan['metadata'] if x['name']==name)
            path=OUT/(name+'.after.bin');remote='/tmp/x910-linuxroot-'+name+'.bin'
            device.adb('push',str(path),remote)
            if device.shell('sha256sum '+remote).split()[0]!=m['after_sha256']:raise RuntimeError('uploaded metadata hash mismatch')
            device.guard()
            device.shell(f'dd if={remote} of=/dev/block/sda bs={BLOCK} seek={m["lba"]} count={m["blocks"]} conv=notrunc 2>/dev/null')
            device.shell('sync')
            if sha(device.read(m['lba'],m['blocks']))!=m['after_sha256']:raise RuntimeError('metadata readback mismatch')
            plan['written'].append(name);(OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
            print('Written and readback verified:',name,flush=True)
        total,current=device.metadata();byname={m['name']:m for m in current}
    if any(byname[m['name']]['data']!=m['data'] for m in expected):raise RuntimeError('GPT differs from expected bytes')
    result=evaluate(total,current)
    actual=next(p for p in result['primary']['partitions'] if p['index']==35)
    if (actual['first_lba'],actual['last_lba'],actual['unique_guid'])!=(START,NEW_LAST,PART_UUID):raise RuntimeError('final partition mismatch')
    kernel_bytes=int(device.shell('blockdev --getsize64 /dev/block/by-name/linuxroot'))
    plan.update(status='GPT and filesystem verified; kernel geometry '+('updated' if kernel_bytes==NEW_BLOCKS*BLOCK else 'requires refresh'),
                kernel_partition_bytes=kernel_bytes,filesystem_bytes=NEW_BLOCKS*BLOCK,partition=actual,
                boot_sha256_after=device.shell('sha256sum /dev/block/by-name/boot').split()[0])
    (OUT/'superblock-after.txt').write_text(superblock+'\n');(OUT/'gpt-after.json').write_text(json.dumps(result,indent=2)+'\n')
    (OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    print(json.dumps({'status':plan['status'],'filesystem_gib':NEW_BLOCKS*BLOCK/1024**3,'freed_gib':128,'new_last_lba':NEW_LAST},indent=2))

if __name__=='__main__':main()
