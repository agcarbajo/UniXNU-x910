#!/usr/bin/env python3
"""Read GPT metadata and running TWRP hardware evidence; never write device storage."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
from inspect_gpt import Capture,audit

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial',required=True,choices=[__import__('os').environ['X910_ADB_SERIAL']])
    args=parser.parse_args()
    def adb(*cmd):
        return subprocess.check_output(['adb','-s',args.serial,*cmd],stderr=subprocess.PIPE,timeout=90)
    def shell(cmd):return adb('shell',cmd).decode().strip()
    if adb('get-state').strip()!=b'recovery':raise RuntimeError('TWRP required')
    if not shell('getprop ro.twrp.version') or 'androidboot.em.model=SM-X910' not in shell('cat /proc/cmdline').split():
        raise RuntimeError('TWRP/model mismatch')
    if shell('getprop ro.boot.bootloader')!='X910XXS5CYG1':raise RuntimeError('firmware mismatch')
    out=ROOT/'artifacts/port'/datetime.now(timezone.utc).strftime('x910-evidence-%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True,exist_ok=False)
    facts={
        'read_only':True,'model':'SM-X910','firmware':'X910XXS5CYG1',
        'source':'running TWRP; runtime DT must be compared against stock DT before porting',
        'boot_backup_created':False,'luns':[],
        'mounts':shell('cat /proc/mounts'),'cpu_online':shell('cat /sys/devices/system/cpu/online'),
        'meminfo':shell('cat /proc/meminfo'),
        'cpu_midr':[shell(f'cat /sys/devices/system/cpu/cpu{i}/regs/identification/midr_el1') for i in range(8)],
    }
    fdt=adb('exec-out','cat','/sys/firmware/fdt')
    if len(fdt)<40 or fdt[:4]!=b'\xd0\x0d\xfe\xed' or int.from_bytes(fdt[4:8],'big')!=len(fdt):
        raise RuntimeError('runtime FDT header/size mismatch')
    (out/'twrp-runtime.dtb').write_bytes(fdt)
    for node in ['sda','sdb','sdc','sdd','sde','sdf']:
        device='/dev/block/'+node
        block=int(shell(f'cat /sys/class/block/{node}/queue/logical_block_size'))
        total=int(shell('blockdev --getsize64 '+device))
        if block!=4096 or total%block or total<8*1024*1024:raise RuntimeError('unexpected LUN geometry')
        span=1024*block
        tail_first=total//block-1024
        head=adb('exec-out',f'dd if={device} bs={block} count=1024 2>/dev/null')
        tail=adb('exec-out',f'dd if={device} bs={block} skip={tail_first} count=1024 2>/dev/null')
        if len(head)!=span or len(tail)!=span:raise RuntimeError('truncated GPT capture')
        (out/(node+'.head.bin')).write_bytes(head);(out/(node+'.tail.bin')).write_bytes(tail)
        capture=Capture(total,[(0,head),(total-span,tail)])
        result=audit(capture.read,total,block);result['node']=device
        if result['consistent']:
            gaps=[];cursor=result['primary']['first_usable']
            for part in sorted(result['primary']['partitions'],key=lambda p:p['first_lba']):
                if part['first_lba']>cursor:
                    gaps.append({'first_lba':cursor,'last_lba':part['first_lba']-1,'bytes':(part['first_lba']-cursor)*block})
                cursor=max(cursor,part['last_lba']+1)
            last=result['primary']['last_usable']
            if cursor<=last:gaps.append({'first_lba':cursor,'last_lba':last,'bytes':(last-cursor+1)*block})
            result['unallocated_gaps']=gaps
        facts['luns'].append(result)
    facts['sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}
    (out/'evidence.json').write_text(json.dumps(facts,indent=2)+'\n')
    summary={'directory':str(out),'read_only':True,'boot_backup_created':False,
             'luns':[{'node':p['node'],'consistent':p['consistent'],'assessment':p['assessment'],
                      'partitions':len(p['primary'].get('partitions',[])),
                      'gaps':p.get('unallocated_gaps',[])} for p in facts['luns']]}
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
