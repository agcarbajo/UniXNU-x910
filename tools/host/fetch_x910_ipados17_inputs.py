"""Fetch pinned iPadOS inputs locally; no tablet writes or remote uploads."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import tomllib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/scripts'))
from unixnu.ipsw import Ipsw, im4p_payload


def main():
    import lzfse
    board=tomllib.loads((ROOT/'sources/UniXNU-sheng/board.toml').read_text())
    class Context:
        out_root=ROOT/'artifacts/xnu-ipados17-inputs'
        def option_text(self,*args):return None
    ctx=Context();ctx.board=board
    source=Ipsw(ctx)
    source.cache.mkdir(parents=True,exist_ok=True)
    (source.cache/'BuildManifest.plist').write_bytes(source.zip.read('BuildManifest.plist'))
    inventory={name:dict(zip(('member','bytes','compressed_bytes'),source.info(name)))
               for name,value in source.identity['Manifest'].items() if value.get('Info',{}).get('Path')}
    (source.cache/'components.json').write_text(json.dumps(inventory,indent=2)+'\n')
    kernel=source.extract('KernelCache')
    out=source.cache/'kernelcache.decompressed'
    pin=board['kernel']['prelink']['kernelcache_sha256']
    if not out.exists() or hashlib.sha256(out.read_bytes()).hexdigest()!=pin:
        data=lzfse.decompress(im4p_payload(kernel.read_bytes()))
        if data[:4]==bytes.fromhex('cafebabe'):
            count=struct.unpack_from('>I',data,4)[0]
            if count>16 or 8+20*count>len(data):raise ValueError('Invalid fat header')
            slices=[struct.unpack_from('>5I',data,8+20*i) for i in range(count)]
            matches=[s for s in slices if s[0]==0x100000c and s[1]==0]
            if len(matches)!=1:raise ValueError('Require one ordinary ARM64 slice')
            _,_,offset,length,_=matches[0]
            if offset+length>len(data):raise ValueError('Slice out of bounds')
            data=data[offset:offset+length]
        if hashlib.sha256(data).hexdigest()!=pin:raise ValueError('Pinned kernelcache mismatch')
        out.write_bytes(data)
    for component in ('StaticTrustCache','Cryptex1,SystemTrustCache','RestoreTrustCache','DeviceTree'):
        source.extract(component)
    print(json.dumps(dict(kernelcache=str(out),sha256=pin,bytes=out.stat().st_size,
                         source_product=board['ipsw']['product'],build=board['ipsw']['build'],
                         uploaded=False,tablet_written=False),indent=2))


if __name__=='__main__':main()
