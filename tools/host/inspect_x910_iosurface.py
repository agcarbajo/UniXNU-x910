"""Read the original IOSurface matching contract from the pinned kernelcache."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho,backed_offset,unserialize_xml
p=ROOT/'artifacts/xnu-ipados17-inputs/ipsw/21H461/kernelcache.decompressed'
b=p.read_bytes();m=macho(b);s=next(s for s in m['segments'] if s['name']=='__PRELINK_INFO')
at=backed_offset(m['segments'],s['va'],s['filesize'],len(b));metadata=unserialize_xml(b[at:at+s['filesize']])
entry=next(e for e in metadata['_PrelinkInfoDictionary'] if e['CFBundleIdentifier']=='com.apple.iokit.IOSurface')
result=dict(bundle=entry['CFBundleIdentifier'],personalities=entry.get('IOKitPersonalities',{}))
out=ROOT/'artifacts/native-ram-block-diagnostic/c13-iosurface';out.mkdir(exist_ok=True)
(out/'original-matching.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
