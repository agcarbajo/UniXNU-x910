"""Qualify the pinned original display ABI locally; export only headers/addresses.

Apple binaries stay local. Reuses sheng's exact static instruction checks.
"""
from pathlib import Path
import hashlib,json,sys,re
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho,backed_offset,exports
candidate=ROOT/'artifacts/xnu-display-reference/kernel.macho'
blob=candidate.read_bytes();plan=json.loads(candidate.with_suffix('.json').read_text());image=macho(blob)
def require(condition,why):
    if not condition:raise RuntimeError(why)
def read(va,n):
    at=backed_offset(image['segments'],va,n,len(blob));return blob[at:at+n]
require(hashlib.sha256(blob).hexdigest()==plan['candidate_sha256'],'Reference candidate identity')
require(plan['original_executable_sha256']['com.apple.iokit.IOMobileGraphicsFamily']=='2e044ee68c1650397e1435234ca6459206262e4c7ed709cb7131c6f664f9bd9b','Pinned family')
# Execute only the pure static audit, ending before its historical runtime record.
source=(ROOT/'sources/UniXNU/scripts/audit-mobile-graphics-legacy.py').read_text()
body=source[source.index('def vptr(pc):'):source.index("runtime=ROOT/")]
names={n:v for v,group in exports(blob,image).items() for n in group}
text=next(e for e in plan['extents'] if e['module']=='com.apple.iokit.IOMobileGraphicsFamily' and e['segment']=='__TEXT_EXEC')
require(hashlib.sha256(read(text['va'],text['size'])).hexdigest()==plan['original_executable_sha256']['com.apple.iokit.IOMobileGraphicsFamily'],'Complete family bytes')
import struct
exec(body)
methods=[dict(slot=i,address=hex(va),abstract=i in pure) for i,va in enumerate(legacy)]
upstream=(ROOT/'sources/UniXNU-sheng/scripts/build-native-legacy-display.py').read_text()
OUT=ROOT/'ci-worktree/ci';OUT.mkdir(exist_ok=True)
exec(upstream[upstream.index("header='''"):upstream.index("print(run(['python3',ROOT/'scripts/build-arm-driver.py','NativeLegacyDisplay']")])
bindings={'__ZN25IOMobileFramebufferLegacyC2EPK11OSMetaClass':0xfffffff0057865cc,
          '__ZN25IOMobileFramebufferLegacyD2Ev':0xfffffff005786618,
          '__ZN25IOMobileFramebufferLegacy10gMetaClassE':0xfffffff006b35940,
          '__ZTV25IOMobileFramebufferLegacy':legacy_vptr-16}
exec(upstream[upstream.index('# Exact original IOSurface getters'):upstream.index("asm=OUT/'original-bindings.S'")])
native={str(i):sorted(n for n,v in names.items() if v==va) for i,va in enumerate(legacy) if i<168}
record=dict(original_kernelcache_sha256=plan['original_sha256'],family_text_sha256=plan['original_executable_sha256']['com.apple.iokit.IOMobileGraphicsFamily'],
            methods=methods,native_base_names=native,abstract_slots=pure,bindings={n:hex(v) for n,v in bindings.items()},
            original_instructions_modified=False,runtime_qualified_on_x910=False)
(OUT/'x910-display-abi.json').write_text(json.dumps(record,indent=2)+'\n')
# Adapt only the board integration. Keep the driver and framebuffer contracts.
probe=(ROOT/'sources/UniXNU-sheng/package/LegacyDisplayProbe.cpp').read_text()
a=probe.index('// Every framebuffer user client seen');b=probe.index('// The display object\'s state words',a)
probe=probe[:a]+probe[b:]
a=probe.index('extern "C" unsigned native_legacy_clients_dump');b=probe.index('void native_legacy_client_observed',a)
probe=probe[:a]+probe[b:]
probe=probe.replace('    if(client && !status)interpose(client,native_legacy_client_pid);\n','')
for fn in ('native_hid_input_probe','native_keystore_probe','native_touch_probe','sheng_cpufreq_probe','sheng_gpu_power_probe'):
    probe=probe.replace('extern void '+fn+'(void);\n','').replace('    '+fn+'();\n','')
def remove_braced(text,start):
    brace=text.index('{',start);depth=1;end=brace+1
    while depth:
        if text[end]=='{':depth+=1
        elif text[end]=='}':depth-=1
        end+=1
    return text[:start]+text[end:]
# BOOT_PROGRESS is disabled on X910. Remove optional painting coordination,
# rather than creating dummy definitions for unavailable diagnostic services.
probe=re.sub(r'^extern .*boot_progress_.*\n','',probe,flags=re.M)
probe=probe.replace('static IOMemoryMap *diagnosticAnchorMapping;\n','')
start=probe.index('bool native_legacy_prepare_scanout(void) {')
end=probe.index('__attribute__((noinline)) void native_legacy_display_checkpoint',start)
probe=probe[:start]+'''bool native_legacy_prepare_scanout(void) {
    native_legacy_prepare_calls=native_legacy_prepare_calls+1;native_legacy_prepare_reason=0;
    if (ml_at_interrupt_context()) {native_legacy_prepare_reason=1;return false;}
    if (!ml_get_interrupts_enabled()) {native_legacy_prepare_reason=2;return false;}
    // X910 has no asynchronous BootProgress painter to coordinate with.
    return true;
}
'''+probe[end:]
for marker in ('    if(boot_progress_pulse_anchor && !diagnosticAnchorMapping)',
               '    if(status!=kIOReturnSuccess && boot_progress_stage)'):
    probe=remove_braced(probe,probe.index(marker))
for marker in ('extern "C" unsigned native_legacy_swap_timeline',
               'extern "C" unsigned native_legacy_prepare_report',
               'extern "C" unsigned native_legacy_properties_now',
               'extern "C" unsigned native_legacy_state_words'):
    probe=remove_braced(probe,probe.index(marker))
require('boot_progress_' not in probe,'No unresolved optional diagnostic services')
require('interpose(' not in probe and 'native_touch_probe' not in probe,'No client vptr interception or Xiaomi hardware probes')
anchor='volatile uint32_t native_legacy_surface_found;'
require(probe.count(anchor)==1,'Surface diagnostics anchor')
probe=probe.replace(anchor,anchor+'\nvolatile uint32_t x910_display_deferred,x910_display_data_ready;\nvolatile uint64_t x910_surface_wait_us;')
anchor='void native_legacy_display_late_probe(void) {'
require(probe.count(anchor)==1,'Late display entry')
gate='''static bool x910_display_wait_for_data(void) {
    unsigned root=0;PE_parse_boot_argn("native-ufs-root",&root,sizeof(root));
    return root==1 && !x910_display_data_ready;
}
'''
probe=probe.replace(anchor,gate+anchor+'''
    // NativeRamBlock and IOSurface both match IOBSD. On the UFS main-system
    // route, let Data finish starting before waiting for the surface root.
    if(x910_display_wait_for_data()){x910_display_deferred=1;return;}
''')
probe=probe.replace('IOService::nameMatching("IOCoreSurfaceRoot")','IOService::serviceMatching("IOSurfaceRoot")')
anchor='    IOService *surface=matching?IOService::waitForMatchingService(matching,5000000000ULL):nullptr;'
require(probe.count(anchor)==1,'Surface wait anchor')
probe=probe.replace(anchor,'''    const uint64_t began=probeNowUs();
    IOService *surface=matching?IOService::waitForMatchingService(matching,30000000000ULL):nullptr;
    x910_surface_wait_us=probeNowUs()-began;''')
probe+='''
extern "C" void x910_display_after_data(void) {
    x910_display_data_ready=1;
    native_legacy_display_late_probe();
}
'''
observer='''
extern void x910_ui_set_display_observer(void (*)(char *,unsigned long));
static void x910_display_snapshot(char *out,unsigned long capacity) {
    if(!out || !capacity)return;
    unsigned long used=strlen(out);if(used>=capacity)return;
    PE_Video video={};int videoError=PE_current_console(&video);
    snprintf(out+used,capacity-used,
      "\\nDISPLAY stage=%u meta=%d init=%u probe=%u start=%u reg=%u parent=%u released=%u"
      "\\nIOSurface status=%d found=%u DT=%u scale_status=%d PM=%u/%x deferred=%u afterData=%u wait_ms=%llu"
      "\\nVIDEO err=%d base=%llx %llux%llu stride=%llu depth=%llu display=%llu rotate=%llu"
      "\\nGOP map=%llx %ux%u scale=%u rotation=%u clients=%u pid=%d status=%x copies=%u bytes=%llu",
      native_legacy_stage,native_legacy_meta_status,native_legacy_init_result,native_legacy_probe_match,
      native_legacy_start_result,native_legacy_registration_calls,native_legacy_parent_match,native_legacy_released,
      native_legacy_surface_status,native_legacy_surface_found,native_legacy_dt_attached,native_legacy_unit_scale_status,
      native_legacy_pm_stage,(unsigned)native_legacy_pm_status,x910_display_deferred,x910_display_data_ready,
      (unsigned long long)(x910_surface_wait_us/1000),videoError,
      (unsigned long long)video.v_baseAddr,(unsigned long long)video.v_width,(unsigned long long)video.v_height,
      (unsigned long long)video.v_rowBytes,(unsigned long long)video.v_depth,(unsigned long long)video.v_display,(unsigned long long)video.v_rotate,
      (unsigned long long)native_legacy_gop_physical,native_legacy_gop_width,native_legacy_gop_height,
      native_legacy_chosen_scale,native_legacy_chosen_rotation,native_legacy_client_calls,native_legacy_client_pid,
      (unsigned)native_legacy_client_status,native_legacy_transfer_calls,(unsigned long long)native_legacy_transfer_bytes);
}
'''
anchor='void native_legacy_display_probe(void);'
require(probe.count(anchor)==1,'Unique display integration entry')
probe=probe.replace(anchor,observer+'\n'+anchor)
anchor='void native_legacy_display_probe(void) {'
require(probe.count(anchor)==1,'Unique display probe body')
probe=probe.replace(anchor,anchor+'\n    x910_ui_set_display_observer(x910_display_snapshot);')
(OUT/'X910LegacyDisplayProbe.cpp').write_text('// X910 adaptation of pinned sheng LegacyDisplayProbe.cpp. BSD-2-Clause-Patent.\n'+probe)
print('PASS: original Legacy slots, constructors, surface getters, refresh/completion contracts; generated board integration')
