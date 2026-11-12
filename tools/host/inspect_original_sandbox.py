from pathlib import Path
import sys,json,struct
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
import native_prelink as n
p=ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/kernelcache.decompressed';d=p.read_bytes();m=n.macho(d)
s=next(s for s in m['segments'] if s['name']=='__PRELINK_INFO');off=n.backed_offset(m['segments'],s['va'],s['filesize'],len(d));entries=n.unserialize_xml(d[off:off+s['filesize']])['_PrelinkInfoDictionary']
e=next(e for e in entries if e['CFBundleIdentifier']=='com.apple.security.sandbox');print(json.dumps(e,indent=2,default=str))
off=n.backed_offset(m['segments'],e['_PrelinkExecutableLoadAddr'],32,len(d));m2=n.macho(d,off)
print(json.dumps(m2['segments'],indent=2))
