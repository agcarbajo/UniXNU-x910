"""Read-only scan of persisted Data pages for launchd log lines inside a time window.

Usage: scan_x910_boot_window.py OUTPUT.json FROM TO
FROM/TO are 'HH:MM:SS' wall-clock strings of 1969-12-31 (the X910 has no RTC; timed
restores the last saved time, so each boot is a contiguous window). Collects every
launchd log line in the window, sorted by timestamp. Never writes a device block.
"""
import binascii, json, re, struct, sys
from pathlib import Path
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'artifacts/native-ram-block-diagnostic'/sys.argv[1]
low,high=sys.argv[2],sys.argv[3]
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
pattern=re.compile(rb'1969-12-31 (\d\d:\d\d:\d\d)\.\d+ [^\n\0]{0,300}')
lines={};pos=0
while pos<len(indices):
    end=pos+1
    while end<len(indices) and end-pos<1024 and indices[end]==indices[end-1]+1:end+=1
    start=indices[pos];data=read(first+1+bb+start,end-pos)
    for m in pattern.finditer(data):
        if low<=m.group(1).decode()<=high:
            lines.setdefault(m.group(0).decode('latin1'),start+m.start()//4096)
    pos=end
ordered=sorted(lines)
out.write_text(json.dumps(dict(present_pages=len(indices),window=[low,high],lines=[dict(page=lines[t],text=t) for t in ordered],
    limitation='Byte scan; wall clock restored by timed, windows of different boots may overlap'),indent=1)+'\n')
print(len(indices),'pages',len(ordered),'lines')
