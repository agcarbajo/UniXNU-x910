"""Read-only bounded scan of persisted Data pages for the MobileGestalt screen cache.

Looks for the original obfuscated MobileGestalt keys MainScreenStaticInfo
(oBbtJ8x+s1q0OkaiocPuog) and main-screen-scale (SNfDJgQFV2Xj7+WnozcJPw) and
the cache markers of com.apple.MobileGestalt.plist. Byte scan only: it is not
APFS extraction, so a hit may be a stale copy. Every page holding a hit is
kept locally for offline binary-plist decoding. Never writes a device block.
"""
import binascii, hashlib, json, struct
from pathlib import Path
import x910_remote_adb as remote

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/native-ram-block-diagnostic/mg-cache-scan'
reference=json.loads((ROOT/'artifacts/native-ram-block-diagnostic/c4-store-header.json').read_text())
first=reference['first_lba'];pages=reference['pages'];bb=(pages+32767)//32768
assert first>=216293376 and first+1+bb+pages<=249716480
assert remote.shell('getprop ro.twrp.version').strip()
assert 'SM-X910' in remote.shell('cat /proc/cmdline')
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
patterns=[b'oBbtJ8x+s1q0OkaiocPuog',b'SNfDJgQFV2Xj7+WnozcJPw',b'CacheExtra',b'CacheVersion',
          b'com.apple.MobileGestalt.plist',b'mobilegestaltcache']
OUT.mkdir(parents=True,exist_ok=True)
hits=[];kept={};checked=0;pos=0
while pos<len(indices):
    end=pos+1
    while end<len(indices) and end-pos<1024 and indices[end]==indices[end-1]+1:end+=1
    start=indices[pos];data=read(first+1+bb+start,end-pos)
    for pattern in patterns:
        at=0
        while (at:=data.find(pattern,at))>=0:
            page=start+at//4096
            hits.append(dict(page=page,offset=at%4096,pattern=pattern.decode()))
            if page not in kept and len(kept)<256:
                raw=data[at//4096*4096:at//4096*4096+4096]
                (OUT/f'page-{page:08x}.bin').write_bytes(raw);kept[page]=hashlib.sha256(raw).hexdigest()
            at+=len(pattern)
    checked+=end-pos;pos=end
    if checked%20000<1024:print('Read-only scan:',checked,'/',len(indices),flush=True)
result=dict(header_sha256=hashlib.sha256(header).hexdigest(),generation=struct.unpack_from('<I',header,56)[0],
            present_pages=len(indices),checked_pages=checked,complete=checked==len(indices),
            limitation='Raw page hits only; no APFS file attribution or freshness guarantee',
            hits=hits,kept_pages={str(k):v for k,v in kept.items()})
(OUT/'scan.json').write_text(json.dumps(result,indent=2)+'\n')
print('Scan complete:',checked,'pages;',len(hits),'hits;',len(kept),'pages kept')
