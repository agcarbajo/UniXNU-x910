"""Qualify, read-only, where SpringBoard's FBSDisplayMode preferredScale comes from.

Inputs: the original 21H461 dyld shared cache extracted from Cryptex1,SystemOS
(044-76034-038.dmg) to artifacts/.tmp/systemos-dyld, and the MobileGestalt
cache bytes read from the persisted Data store by scan_x910_mobilegestalt_cache.py.
Never modifies an Apple file; only reads instructions and strings.
"""
import hashlib, json, plistlib, struct, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld'
sys.argv=[sys.argv[0],str(CACHE)];sys.path.insert(0,str(ROOT/'tools/dsc'))
import dsc, dis, sel
def require(v,why):
    if not v:raise SystemExit('FAIL: '+why)
def sha(va,n):return hashlib.sha256(dsc.read(va,n)).hexdigest()
def text(va,n):return '\n'.join(dis.dis(va,n))
def cfstr(va):return sel.cstr(struct.unpack_from('<Q',dsc.read(va,32),16)[0]&0xfffffffff)
# 1. Original initializer (same bytes as sheng's qualified reference) and field layout.
require(sha(0x19f3d0500,584)=='ca4857e6617670f2369a0a6eb68be09e29135ce5dfda19ac1ea829229f0cc0ec','original mode initializer')
init=text(0x19f3d0500,584)
for needle in ('stp\tx25, x26, [x19, #8]','str\tx24, [x19, #24]','stp\td0, d8, [x19, #32]','stp\tx23, x22, [x19, #48]',
               'str\tx21, [x19, #64]','strb\tw27, [x19, #72]','19f3d0744: brk\t#0'):
    require(needle in init,'initializer layout '+needle)
# 2. FrontBoardServices caller (return address of hardware frame 0) builds the mode from CADisplayMode.
caller=text(0x19f3e1ebc,0xd4)
names={a:sel.stub(a) for a in (0x19f477f20,0x19f472c80,0x19f475080,0x19f475580,0x19f46f160)}
require(names[0x19f475080]=='preferredScale' and names[0x19f46f160].startswith('_initWithWidth:height:preferredScale:scaleOverride:'),'caller selectors')
require('19f3e1f74: mov\tx4, x24' in caller and '19f3e1f18: bl\t#602472   -> 19f475080' in caller,'preferredScale argument is [CADisplayMode preferredScale]')
# 3. QuartzCore internal-panel preferred scale: MGGetFloat32Answer("main-screen-scale", 2.0).
qc=text(0x189570760,0x4c)
require(cfstr(0x1e693b640)=='main-screen-scale' and 'tbnz\tw9, #4' in qc and 'fmov\ts0, #2.00000000' in qc and 'fcvtzu\tx0, s0' in qc,
        'QuartzCore internal panel scale from MobileGestalt')
# 4. libMobileGestalt: main-screen-scale = float MainScreenStaticInfo+12; that field = /chosen display-scale, default 0.
require('ldr\ts0, [x2, #12]!' in text(0x1a020f8ec,4),'main-screen-scale selects +12')
ms=text(0x1a0215704,0x300)
require(sel.cstr(0x1a026e13c)=='IODeviceTree:/chosen' and cfstr(0x1e7c9a1d0)=='display-scale' and cfstr(0x1e7c9a290)=='oBbtJ8x+s1q0OkaiocPuog' and
        '1a021574c: mov\tw2, #0' in ms and 'scvtf\ts0, w19' in ms and 'stp\ts0, s8, [sp, #108]' in ms,'MainScreenStaticInfo scale from /chosen display-scale, default 0')
# 5. Persisted hardware cache (read-only scan).
raw=(ROOT/'artifacts/native-ram-block-diagnostic/mg-cache-scan-c13/run-65544-16.bin').read_bytes()[16384:16384+7290]
plist=plistlib.loads(raw);info=plist['CacheExtra']['oBbtJ8x+s1q0OkaiocPuog']
fields=struct.unpack('<3iffi',info)
require(plist['CacheVersion']=='21H461' and fields[3]==0.0,'persisted cache has scale 0')
out=dict(mode_initializer='0x19f3d0500',caller='0x19f3e1ebc',caller_selectors={hex(k):v for k,v in names.items()},
    quartzcore_scale_function='0x189570760',mg_key_main_screen_scale='SNfDJgQFV2Xj7+WnozcJPw',
    mg_key_main_screen_static_info='oBbtJ8x+s1q0OkaiocPuog',static_info_source='IODeviceTree:/chosen display-scale (default 0), display-rotation (default -1)',
    persisted_cache=dict(page=65548,cache_version=plist['CacheVersion'],cache_uuid=plist['CacheUUID'],sha256=hashlib.sha256(raw).hexdigest(),
        main_screen_static_info=dict(width=fields[0],height=fields[1],dot_pitch=fields[2],scale=fields[3],rotation=fields[4],screen_class=fields[5])),
    apple_files_modified=False,hardware_object_bytes_measured=False)
path=ROOT/'artifacts/native-ram-block-diagnostic/mg-cache-scan-c13/display-scale-chain.json'
path.write_text(json.dumps(out,indent=2)+'\n')
print('PASS: preferredScale <- CADisplayMode <- MobileGestalt main-screen-scale <- cached MainScreenStaticInfo scale',fields[3])
