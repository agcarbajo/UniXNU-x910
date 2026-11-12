"""Read-only byte scan of persisted Data pages for text around chosen patterns.

Usage: scan_x910_data_text.py OUTPUT.json PATTERN [PATTERN...]
Keeps up to 600 bytes before and 1200 after each hit, deduplicated. Not an APFS extraction: earlier boots are included and text split
across non-contiguous pages is missed. Never writes a device block.
"""
import binascii, json, re, struct, sys
from pathlib import Path
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'artifacts/native-ram-block-diagnostic'/sys.argv[1]
patterns=[p.encode() for p in sys.argv[2:]]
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
pattern=re.compile(b'|'.join(re.escape(p) for p in patterns))
hits={};pos=0
while pos<len(indices):
    end=pos+1
    while end<len(indices) and end-pos<1024 and indices[end]==indices[end-1]+1:end+=1
    start=indices[pos];data=read(first+1+bb+start,end-pos)
    last=-1
    for m in pattern.finditer(data):
        if m.start()<last:continue
        last=m.start()+1200
        text=data[max(0,m.start()-600):m.start()+1200].replace(b'\0',b' ').decode('latin1')
        hits.setdefault(text,(start+m.start()//4096,m.group(0).decode('latin1')))
    pos=end
out.write_text(json.dumps(dict(present_pages=len(indices),hits=[dict(page=p,match=k,text=t) for t,(p,k) in sorted(hits.items(),key=lambda kv:kv[1][0])]),indent=1)+'\n')
print(len(indices),'pages',len(hits),'hits')
