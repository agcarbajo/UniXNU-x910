"""Read-only bounded scan of persisted iPadOS Data pages for UI diagnostics.

This is a byte scan, not APFS extraction: snippets may be stale or unrelated.
Never stores a full Data image and never writes any device block.
"""
import binascii, hashlib, json, re, struct
from pathlib import Path
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
reference=json.loads((ROOT/'artifacts/native-ram-block-diagnostic/c4-store-header.json').read_text())
first=reference['first_lba'];pages=reference['pages'];bb=(pages+32767)//32768
assert first>=216293376 and first+1+bb+pages<=249716480
assert remote.shell('getprop ro.twrp.version').strip()
def read(start,count):
    assert first<=start and 0<count<=1024 and start+count<=first+1+bb+pages
    data=remote.exec_out('dd','if=/dev/block/sda','bs=4096','skip='+str(start),'count='+str(count))
    if len(data)!=count*4096:raise RuntimeError('Short device read')
    return data
header=read(first,1)
assert header[:8]==b'SHNGDATA' and struct.unpack_from('<IIQ',header,8)==(1,64,pages)
assert struct.unpack_from('<I',header,60)[0]==binascii.crc32(header[:60])
assert header[24:56].hex()==reference['seed_sha256']
bits=read(first+1,bb)
indices=[i for i in range(pages) if bits[i>>3]>>(i&7)&1]
matches=[];seen=set();checked=0;pos=0;occurrences={};retained={}
patterns=[b'FBSDisplayMode',b'Termination Reason',b'bug_type',b'SpringBoard[',b'backboardd[',b'CADisplay',b'assertion failed',b'Unable to obtain a task name port',b'BKSHID',b'failed to find the main']
while pos<len(indices):
    end=pos+1
    while end<len(indices) and end-pos<1024 and indices[end]==indices[end-1]+1:end+=1
    start=indices[pos];data=read(first+1+bb+start,end-pos)
    for pattern in patterns:
        at=0
        while (at:=data.find(pattern,at))>=0:
            left=max(data.rfind(b'\0',max(0,at-100),at),at-100)+1
            right=data.find(b'\0',at,min(len(data),at+450))
            if right<0:right=min(len(data),at+450)
            text=re.sub(r'[^\x20-\x7e\n\t]','?',data[left:right].decode('ascii',errors='replace'))
            key=(pattern,text)
            occurrences[pattern.decode()]=occurrences.get(pattern.decode(),0)+1
            if key not in seen and retained.get(pattern,0)<30:
                retained[pattern]=retained.get(pattern,0)+1
                seen.add(key);matches.append(dict(page=start+at//4096,pattern=pattern.decode(),snippet=text))
            at+=len(pattern)
    checked+=end-pos;pos=end
    if checked%10000<1024:print('Read-only scan:',checked,'/',len(indices),flush=True)
result=dict(header_sha256=hashlib.sha256(header).hexdigest(),generation=struct.unpack_from('<I',header,56)[0],
            present_pages=len(indices),checked_pages=checked,complete=checked==len(indices),
            limitation='Raw snippets only; no APFS file attribution or freshness guarantee; at most 30 snippets per pattern',
            occurrences=occurrences,matches=matches)
(ROOT/'artifacts/native-ram-block-diagnostic/c14-ui-overlay-scan.json').write_text(json.dumps(result,indent=2)+'\n')
print('Scan complete:',checked,'pages;',len(matches),'bounded distinct snippets')
