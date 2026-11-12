"""Read-only scan of persisted Data pages for the X910 timed report (x910-userland-probe-file=1).

Usage: scan_x910_report_file.py OUTPUT.json
The kernel rewrites /private/var/db/x910-report.txt once a minute; APFS copy-on-write leaves
earlier rounds (and earlier boots) in other pages. Collects every X910REPORT-BEGIN..END block,
deduplicated, ordered by uptime and round. Never writes a device block.
"""
import binascii, json, os, re, struct, subprocess, sys
from pathlib import Path
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'artifacts/native-ram-block-diagnostic'/sys.argv[1]
reference=json.loads((ROOT/'artifacts/native-ram-block-diagnostic/c4-store-header.json').read_text())
first=reference['first_lba'];pages=reference['pages'];bb=(pages+32767)//32768
batch=int(os.environ.get('X910_SCAN_BATCH_PAGES','8192'))
assert 1<=batch<=8192
assert remote.shell('getprop ro.twrp.version').strip()
# Stage the binary-clean reader once per scan, in recovery RAM. Restaging it for
# every 4 MiB read adds a second ADB round trip hundreds of times per boot.
reader='/tmp/x910-report-binary-read.sh'
remote.shell("printf '%s' 'ZXhlYyAiJEAiIDI+L2Rldi9udWxsCg==' | base64 -d > "+reader+'\n')
def read(start,count):
    assert first<=start and 0<count<=8192 and start+count<=first+1+bb+pages
    data=subprocess.run(remote.adb_command('exec-out','sh',reader,'dd','if=/dev/block/sda','bs=4096',
                        'skip='+str(start),'count='+str(count)),capture_output=True,check=True,timeout=180).stdout
    if len(data)!=count*4096:raise RuntimeError('Short device read')
    return data
header=read(first,1)
assert header[:8]==b'SHNGDATA' and struct.unpack_from('<I',header,60)[0]==binascii.crc32(header[:60])
bits=read(first+1,bb)
indices=[i for i in range(pages) if bits[i>>3]>>(i&7)&1]
pattern=re.compile(rb'X910REPORT-BEGIN round=(\d+) uptime=(\d+) s[^\0]{0,8000}?X910REPORT-END')
reports={};fragments={};pos=0;next_progress=32768
row=re.compile(rb'GPU[BUFTSX0-9WIJ]+ [^\n\0]{0,160}')
while pos<len(indices):
    end=pos+1
    while end<len(indices) and end-pos<batch and indices[end]==indices[end-1]+1:end+=1
    start=indices[pos];data=read(first+1+bb+start,end-pos)
    for m in row.finditer(data):
        fragments[m.group(0).decode('latin1')]=start+m.start()//4096
    for m in pattern.finditer(data):
        reports.setdefault(m.group(0).decode('latin1'),(int(m.group(2)),int(m.group(1)),start+m.start()//4096))
    pos=end
    if pos>=next_progress:
        print('scan',pos,'/',len(indices),'pages',len(reports),'reports',flush=True)
        next_progress=pos+32768
ordered=sorted(reports.items(),key=lambda kv:kv[1])
out.write_text(json.dumps(dict(present_pages=len(indices),gpu_rows=sorted(fragments,key=fragments.get),reports=[dict(uptime=u,round=r,page=p,text=t) for t,(u,r,p) in ordered],
    limitation='Byte scan; blocks split across non-contiguous pages are missed; earlier boots included'),indent=1)+'\n')
print(len(indices),'pages',len(ordered),'reports')
for t,_ in ordered[-2:]:print(t)
