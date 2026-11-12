"""Read-only scan of persisted Data pages for iOS crash reports (.ips) of one process.

Usage: scan_x910_crash_reports.py OUTPUT.json PROCESS
Finds the JSON header line ReportCrash writes ({"app_name":"<PROCESS>"... "bug_type":...}) and keeps the following 256 KiB of
the same contiguous run, where the report body (exception, termination reason, application specific information, the
crashed thread's frames) follows. Never writes a device block; same Data page store and limits as scan_x910_report_file.py.
"""
import binascii, json, re, struct, sys
from pathlib import Path
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'artifacts/native-ram-block-diagnostic'/sys.argv[1]
name=sys.argv[2].encode()
reference=json.loads((ROOT/'artifacts/native-ram-block-diagnostic/c4-store-header.json').read_text())
first=reference['first_lba'];pages=reference['pages'];bb=(pages+32767)//32768
assert remote.shell('getprop ro.twrp.version').strip()
def read(start,count):
    assert first<=start and 0<count<=1024 and start+count<=first+1+bb+pages
    data=remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip='+str(start),'count='+str(count))
    if len(data)!=count*4096:raise RuntimeError('Short device read')
    return data
header=read(first,1)
assert header[:8]==b'SHNGDATA' and struct.unpack_from('<I',header,60)[0]==binascii.crc32(header[:60])
bits=read(first+1,bb)
indices=[i for i in range(pages) if bits[i>>3]>>(i&7)&1]
pattern=re.compile(rb'\{"app_name":"'+re.escape(name)+rb'"[^\n]{0,600}"bug_type":"(\d+)"[^\n]{0,600}')
found={};pos=0
while pos<len(indices):
    end=pos+1
    while end<len(indices) and end-pos<1024 and indices[end]==indices[end-1]+1:end+=1
    start=indices[pos];data=read(first+1+bb+start,end-pos)
    for m in pattern.finditer(data):
        found.setdefault(m.group(0).decode('latin1'),(start+m.start()//4096,data[m.start():m.start()+262144].decode('latin1')))
    pos=end
out.write_text(json.dumps([dict(header=h,page=p,text=t) for h,(p,t) in sorted(found.items(),key=lambda kv:kv[0])],indent=1)+'\n')
print(len(indices),'pages',len(found),'reports for',name.decode())
