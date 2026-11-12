#!/usr/bin/env python3
"""X910 version of UniXNU-sheng-ipados27 scripts/build-gop-legacy-display-27.py (965460a): bind the owned GOP backend to the original
IOMobileFramebufferLegacy of the iPadOS 27 (24A446) fileset, exactly as sheng does, plus the GOP presenter and the keystore state
service. Differences, all X910:
  * The probe sources are the vendored copies in device display/ (LegacyDisplayProbe.cpp, KeyStoreProbe.cpp, unchanged; PROVENANCE);
    they are copied into build/native-legacy-display/src so the kernel link's source-hash check reads them inside the tree.
  * Of sheng's board drivers GpuPowerProbe (GPU power/GMU/Metal publication, same SoC) and ButtonProbe (PMIC power/volume keys, same
    wiring) are built; the others (Novatek SPI touch, Wi-Fi, ADSP/audio, battery, backlight, cpufreq, DPU timing) get empty probe
    entries (display/X910Display27Stubs.cpp).
  * touch1: sheng's iPadOS 27 HID input (NativeHidInput through the public IOHIDFamily source API, bound to the original IOHIDDevice
    of this fileset with hid-device-24A446.json exactly as sheng's recipe does, and HidInputProbe) with the X910 GT9916 touch
    (display/X910TouchProbe.cpp: the iPadOS 17 I2C4/GPI sequences) as its contact source instead of sheng's Novatek SPI touch.
The class ABI (vtable targets and diversities, instance size, field offsets, original bindings) comes from the reviewed fixture
legacy-display-24A446.json; no original instruction or vtable is changed.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import kernel_target
from kernel_target import ARCH, IOS_VERSION, TRIPLE
if ARCH != 'arm64e' or IOS_VERSION.split('.')[0] != '27':
    raise SystemExit('This Legacy display builder only supports arm64e iPadOS 27 (24A446).')
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/native-legacy-display'
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'kits/XnuPrelink'))
ABI_PATH = Path(__file__).resolve().with_name('legacy-display-24A446.json')
abi = json.loads(ABI_PATH.read_text())
slide = int(abi['collection_slide'], 16)
# Original targets are fixed collection addresses. XnuPrelink recomputes the
# BTI/B adapter displacement after placing native text; no prior build is needed.
slots = [(int(t, 16), int(d, 16)) for t, d in abi['slots']]
D, R = abi['display'], abi['request']


def run(cmd, **kw):
    return subprocess.check_output([str(x) for x in cmd], timeout=300, **kw)


def require(v, why):
    if not v:
        raise SystemExit(why)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def discriminator(name):
    """clang ptrauth_string_discriminator: SipHash-2-4 with the fixed key, modulo 0xffff, plus one."""
    mask = (1 << 64) - 1
    rotl = lambda x, b: ((x << b) | (x >> (64 - b))) & mask  # noqa: E731
    key = bytes([0xb5, 0xd4, 0xc9, 0xeb, 0x79, 0x10, 0x4a, 0x79, 0x6f, 0xec, 0x8b, 0x1b, 0x42, 0x87, 0x81, 0xd4])
    k0, k1 = struct.unpack('<2Q', key)
    v = [0x736f6d6570736575 ^ k0, 0x646f72616e646f6d ^ k1, 0x6c7967656e657261 ^ k0, 0x7465646279746573 ^ k1]

    def rounds(n):
        for _ in range(n):
            v[0] = (v[0] + v[1]) & mask; v[1] = rotl(v[1], 13) ^ v[0]; v[0] = rotl(v[0], 32)
            v[2] = (v[2] + v[3]) & mask; v[3] = rotl(v[3], 16) ^ v[2]
            v[0] = (v[0] + v[3]) & mask; v[3] = rotl(v[3], 21) ^ v[0]
            v[2] = (v[2] + v[1]) & mask; v[1] = rotl(v[1], 17) ^ v[2]; v[2] = rotl(v[2], 32)
    data = name.encode()
    full = len(data) & ~7
    for i in range(0, full, 8):
        m = struct.unpack_from('<Q', data, i)[0]
        v[3] ^= m; rounds(2); v[0] ^= m
    b = len(data) << 56 & mask
    for i, c in enumerate(data[full:]):
        b |= c << (8 * i)
    v[3] ^= b; rounds(2); v[0] ^= b; v[2] ^= 0xff; rounds(4)
    return (v[0] ^ v[1] ^ v[2] ^ v[3]) % 0xffff + 1


# Prototypes of the original slots the owned backend overrides or calls; every other slot is an opaque dispatch target.
PROTOTYPES = {
    'isMainDisplay': 'bool isMainDisplay()', 'getDotPitch': 'IOReturn getDotPitch(uint32_t *)',
    'supportedFrameInfo': 'IOReturn supportedFrameInfo(uint32_t,uint32_t *,char *,uint32_t *)=0',
    'getDisplayDimensions': 'void getDisplayDimensions(uint32_t *,uint32_t *)', 'startHardware': 'bool startHardware()',
    'kickSwapQueue': 'void kickSwapQueue()', 'completeCurrentSwap': 'void completeCurrentSwap()',
    'validateSwap': 'bool validateSwap(const OriginalLegacySwapRequest *)',
    'getRefreshAttributes': 'bool getRefreshAttributes(uint64_t *,bool)',
    'collectCompletionReports': 'IOReturn collectCompletionReports(uint32_t,void *,uint32_t *,uint32_t)=0',
    'applyStateRequest': 'int applyStateRequest(OriginalLegacyStateRequest *,bool)',
    # Slot 366: swap_wait_gated calls it (this only, result logged) after a swap waited 5 s, then cancels its own queue (slot 367).
    'cancelSwapsAfterTimeout': 'bool cancelSwapsAfterTimeout()',
    # Slot 316 initializes optional family state and returns void; x0 is not an IOSurface result.
    'create_default_fb_surface': 'void create_default_fb_surface()'}
by_slot = {slot: name for name, slot in abi['methods'].items()}
pure = {i for i, (t, _) in enumerate(slots) if t == slots[214][0]}
renames = []
for base, (name, suffix) in abi['names'].items():
    mangled = f'_ZN25IOMobileFramebufferLegacy{len(name)}{name}{suffix}'
    slot = abi['methods'].get(base) or int(base[len('opaque'):])
    require(discriminator(mangled) == slots[slot][1], f'Reviewed name {name} has the diversity of slot {slot}')
    renames.append(f'#define {base} {name}\n')
leaves = ' '.join(f'LEAF({i})' for i in abi['leaves'])
header = f'''// SPDX-License-Identifier: BSD-2-Clause-Patent
// Opaque ABI storage for the original iPadOS 27 (24A446) class, generated from {ABI_PATH.name}. Each original slot is declared
// under a name whose pointer-authentication discriminator is the original slot's diversity (the names below), so original
// callers authenticate the owned subclass's entries. Only qualified base prototypes may be called from source.
#pragma once
#include <IOKit/IOService.h>
#include <libkern/libkern.h>
extern "C" OSObject *native_legacy_default_surface_create(OSObject *,uint32_t,uint32_t);
struct OriginalLegacySwapRequest;
struct OriginalLegacyStateRequest {{uint32_t skipRequested,requested,skipPowered,powered;uint8_t changed;uint8_t pad[11];}};
static constexpr unsigned kLegacyVsyncClients={D['vsync_clients']};
static constexpr unsigned kRequestRect0={R['rect0']},kRequestRect1={R['rect1']},kRequestMasks={R['masks']},kRequestOptions={R['options']},kRequestDims={R['dims']},kRequestSurfaces={R['surfaces']};
#define NATIVE_LEGACY_LEAVES(LEAF) {leaves}
#define NATIVE_LEGACY_DEFAULT_SURFACE 1
#define NATIVE_LEGACY_CANCEL_SWAPS 1
static constexpr unsigned kLegacyDefaultSurface={D['default_surface']};
{''.join(renames)}class IOMobileFramebufferLegacy : public IOService {{
 OSDeclareAbstractStructors(IOMobileFramebufferLegacy)
 unsigned char originalPrivate[{abi['instance_size']}-sizeof(IOService)];
public:
 bool installDefaultSurface(uint32_t width,uint32_t height) {{
  auto self=reinterpret_cast<unsigned char *>(this);
  OSObject *root=nullptr,*surface=nullptr;
  memcpy(&surface,self+kLegacyDefaultSurface,sizeof(surface));
  if(surface)return true;
  memcpy(&root,self+{D['surface_root']},sizeof(root));
  if(!root)return false;
  surface=native_legacy_default_surface_create(root,width,height);
  if(!surface)return false;
  // Transfer the factory reference to the family; its stop path releases this field.
  memcpy(self+kLegacyDefaultSurface,&surface,sizeof(surface));
  return true;
 }}
 void installBootDimensions(uint32_t width,uint32_t height) {{
  memcpy(reinterpret_cast<unsigned char *>(this)+{D['width']},&width,4);memcpy(reinterpret_cast<unsigned char *>(this)+{D['height']},&height,4);
 }}
 const OriginalLegacySwapRequest *pendingSwapRequest() const {{
  const OriginalLegacySwapRequest *request=nullptr;
  memcpy(&request,reinterpret_cast<const unsigned char *>(this)+{D['head']},sizeof(request));return request;
 }}
 // Tail queue: head {D['head']}, tail pointer {D['tail']}, each request's next {R['next']} and previous-link {R['prev']}; the head moves
 // to the current-swap slot {D['current']} for the original completion body.
 bool activateOnlyPendingSwap(const OriginalLegacySwapRequest *request) {{
  auto self=reinterpret_cast<unsigned char *>(this);
  auto bytes=reinterpret_cast<const unsigned char *>(request);
  const void *current=nullptr,*head=nullptr,*tail=nullptr,*next=nullptr,*previous=nullptr;
  memcpy(&current,self+{D['current']},8);memcpy(&head,self+{D['head']},8);memcpy(&tail,self+{D['tail']},8);
  if(!request || current || head!=request)return false;
  memcpy(&next,bytes+{R['next']},8);memcpy(&previous,bytes+{R['prev']},8);
  if(previous!=self+{D['head']})return false;
  if(next) {{
   const void *link=self+{D['head']};
   memcpy(const_cast<unsigned char *>(reinterpret_cast<const unsigned char *>(next))+{R['prev']},&link,8);
  }} else if(tail!=bytes+{R['next']})return false;
  memcpy(self+{D['current']},&request,8);
  if(next) {{memcpy(self+{D['head']},&next,8);}}
  else {{const void *empty=nullptr,*emptyTail=self+{D['head']};memcpy(self+{D['head']},&empty,8);memcpy(self+{D['tail']},&emptyTail,8);}}
  return true;
 }}
 void free() override;
 bool init(OSDictionary *properties=nullptr) override;
 IOReturn setProperties(OSObject *) override;
 void systemWillShutdown(IOOptionBits) override;
 IOService *probe(IOService *,SInt32 *) override;
 bool start(IOService *) override;
 void stop(IOService *) override;
 IOWorkLoop *getWorkLoop() const override;
 IOReturn newUserClient(task_t,void *,UInt32,IOUserClient **) override;
 IOReturn setPowerState(unsigned long,IOService *) override;
'''
for i in range(168, len(slots)):
    if i in by_slot:
        header += f' virtual {PROTOTYPES[by_slot[i]]};\n'
    elif i in pure:
        header += f' virtual __attribute__((noreturn)) void opaque{i}()=0;\n'
    else:
        header += f' virtual __attribute__((deprecated("Unclassified ABI: never call from source"))) void opaque{i}();\n'
header += f'}};\nstatic_assert(sizeof(IOMobileFramebufferLegacy)=={abi["instance_size"]},"Actual original instance extent");\n'
(OUT / 'OriginalLegacyFramebufferABI.h').write_text(header)
print(run(['python3', ROOT / 'scripts/build-arm-driver.py', 'NativeLegacyDisplay'], text=True), end='')



def macho(data):
    """Load commands, segments and sections of an arm64e relocatable object."""
    magic, cpu, _, _, count = struct.unpack_from('<5I', data)
    require(magic == 0xfeedfacf and cpu == 0x100000c, 'arm64 Mach-O object')
    commands, segments, offset = [], [], 32
    for _ in range(count):
        command, size = struct.unpack_from('<2I', data, offset)
        commands.append((command, offset, size))
        if command == 0x19:
            nsects = struct.unpack_from('<I', data, offset + 64)[0]
            sections = []
            for i in range(nsects):
                at = offset + 72 + 80 * i
                va, length, fileoff = struct.unpack_from('<QQI', data, at + 32)
                sections.append({'name': data[at:at + 16].rstrip(b'\0').decode(), 'va': va, 'size': length,
                                 'fileoff': fileoff, 'command_offset': at})
            segments.append({'sections': sections})
        offset += size
    return {'commands': commands, 'segments': segments}


obj = OUT / 'NativeLegacyDisplay.o'
raw = obj.read_bytes()
image = macho(raw)
st = next(p for c, p, _ in image['commands'] if c == 2)
sy, count, strings, _ = struct.unpack_from('<4I', raw, st + 8)
symbols = []
for i in range(count):
    ix, kind, section, _, va = struct.unpack_from('<IBBHQ', raw, sy + i * 16)
    symbols.append((raw[strings + ix:raw.index(b'\0', strings + ix)].decode(), va, kind))
vtable = next(va for name, va, _ in symbols if name == '__ZTV19NativeLegacyDisplay')
entries = {}
for segment in image['segments']:
    for sec in segment['sections']:
        if sec['va'] <= vtable < sec['va'] + sec['size']:
            ro, rc = struct.unpack_from('<2I', raw, sec['command_offset'] + 56)
            for i in range(rc):
                offset, bits = struct.unpack_from('<2I', raw, ro + i * 8)
                # extern, 8 bytes, ARM64_RELOC_AUTHENTICATED_POINTER
                if bits >> 27 & 1 and bits >> 25 & 3 == 3 and bits >> 28 == 11:
                    word = struct.unpack_from('<Q', raw, sec['fileoff'] + offset)[0]
                    entries[sec['va'] + offset] = (symbols[bits & 0xffffff][0], word)
compiled = [entries.get(vtable + 16 + i * 8) for i in range(len(slots))]
require(all(compiled) and vtable + 16 + len(slots) * 8 not in entries, f'Exact owned {len(slots)}-entry vtable')
for i, (name, word) in enumerate(compiled):
    require(word >> 63 and word >> 48 & 1 and word >> 49 & 3 == 0 and (word >> 32) & 0xffff == slots[i][1],
            f'Slot {i} ({name}) signed with IA, address diversity and the original diversity {slots[i][1]:#x}')
family = range(0xfffffe000a27c000, 0xfffffe000a29a000)
bindings = {name: int(va, 16) + slide for name, va in abi['bindings'].items()}
owned, native = [], []
for i, (name, _) in enumerate(compiled):
    if name.startswith(('__ZN19NativeLegacyDisplay', '__ZNK19NativeLegacyDisplay')):
        owned.append(i)
    elif '25IOMobileFramebufferLegacy' in name:
        require(i not in pure, f'No unresolved original abstract target at slot {i}')
        require(bindings.get(name, slots[i][0] + slide) == slots[i][0] + slide, 'One original address per name')
        bindings[name] = slots[i][0] + slide
    else:
        require(i < 168 and slots[i][0] not in family, f'Slot {i} ({name}) is inherited unchanged by the original family')
        native.append(i)
require(pure <= set(owned), 'Every original abstract slot is implemented by the owned backend')
undefined = {n for n, _, k in symbols if k == 1 and 'IOMobileFramebufferLegacy' in n}
require(undefined <= set(bindings), 'Every original-class import is bound: ' + ', '.join(sorted(undefined - set(bindings))))

asm = OUT / 'original-bindings.S'
# Absolute symbols get no fixup: a pointer to one is neither signed nor moved. Every original function is therefore reached through
# an owned stub in kernel text (the vtable signs and moves it like any native code), whose branch lands on the original. Data
# symbols are reached through GOT entries, which keep their absolute value.
DATA = {'__ZN25IOMobileFramebufferLegacy10gMetaClassE', '__ZTV25IOMobileFramebufferLegacy'}
text, addresses = '.text\n.p2align 2\n', ''
for name, va in sorted(bindings.items()):
    target = f'{va:#x}'
    if name in DATA:
        # Reached through GOT entries: plain pointers that the emitter does not move.
        addresses += f'.globl {name}\n.set {name}, {va:#x}\n'
    else:
        # The absolute target lives in the other object, so the branch stays a relocation the linker resolves.
        addresses += f'.globl {name}.original\n.set {name}.original, {target}\n'
        text += f'.globl {name}\n{name}:\n bti c\n b {name}.original\n'
asm.write_text(text)
(OUT / 'original-addresses.S').write_text(addresses)
sdk = run(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], text=True).strip()
run(['xcrun', 'clang', '-target', TRIPLE, '-isysroot', sdk, '-c', asm, '-o', OUT / 'original-bindings.o'])
run(['xcrun', 'clang', '-target', TRIPLE, '-isysroot', sdk, '-c', OUT / 'original-addresses.S', '-o', OUT / 'original-addresses.o'])
llvm = Path(run(['brew', '--prefix', 'llvm'], text=True).strip()) / 'bin'
late = OUT / 'NativeLegacyDisplay.late.o'
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_NativeLegacyDisplay.cpp', obj, late])

# The board probe and the owned support code, compiled with the kernel's own C++ flags.
r = json.loads((ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))
DEVICE = Path(os.environ.get('UNIXNU_DEVICE') or Path(__file__).resolve().parents[1])
require((DEVICE / 'display/LegacyDisplayProbe.cpp').exists(), 'UNIXNU_DEVICE must name the X910 device tree (display/)')
VENDORED = OUT / 'src'
VENDORED.mkdir(exist_ok=True)
for stem in ('LegacyDisplayProbe.cpp', 'KeyStoreProbe.cpp', 'X910Display27Stubs.cpp', 'X910TouchProbe.cpp', 'NativeHidInput.cpp'):
    (VENDORED / stem).write_bytes((DEVICE / 'display' / stem).read_bytes())
source = VENDORED / 'LegacyDisplayProbe.cpp'


def compile_cpp(src, dst, extra=()):
    cmd, args, i = [], r['arguments'], 0
    while i < len(args):
        value = args[i]
        if value == r['file']:
            cmd.append(str(src))
        elif value == '-o':
            cmd += ['-o', str(dst)]
            i += 1
        elif value in ('-MF', '-MT', '-MJ'):
            i += 1
        elif value == '-Xclang' and args[i + 1].startswith('-W'):
            i += 1
        elif not value.startswith('-W'):
            cmd.append(value)
        i += 1
    cmd += ['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-Wno-unnecessary-virtual-specifier', '-Wno-c99-designator',
            '-Wno-reorder-init-list', '-Wno-deprecated-enum-enum-conversion', '-I', str(ROOT / '.cache/xnu-work/osfmk'), *extra]
    run(cmd, cwd=r['directory'])


def compile_c(src, dst, recipe='osfmk/DEVELOPMENT/startup.o.json'):
    """A C board core with the flags of one kernel C file (osfmk for the cores, bsd for the VFS readers)."""
    rc = json.loads((ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837' / recipe).read_text().strip().rstrip(','))
    cmd, args, i = [], rc['arguments'], 0
    while i < len(args):
        value = args[i]
        if value == rc['file']:
            cmd.append(str(src))
        elif value in ('-o', '-MF', '-MT', '-MJ'):
            if value == '-o':
                cmd += ['-o', str(dst)]
            i += 1
        elif value == '-Xclang' and args[i + 1].startswith('-W'):
            i += 1
        elif not value.startswith('-W'):
            cmd.append(value)
        i += 1
    cmd += ['-Wall', '-Wextra', '-Werror', '-mgeneral-regs-only', '-I', str(ROOT / '.cache/xnu-work/osfmk'), '-I', str(ROOT / 'kits/sheng')]
    run(cmd, cwd=rc['directory'])


compile_cpp(source, OUT / 'LegacyDisplayProbe.o')
support = OUT / 'LegacyDisplaySupport27.cpp'
support.write_text('''// SPDX-License-Identifier: BSD-2-Clause-Patent
// Generated by build-gop-legacy-display-27.py. The iPadOS 27 IOSurface has no allocation-size getter: bound the copy by the
// surface's memory descriptor instead. Board probes not yet built for iPadOS 27 start nothing.
#include <IOKit/IOMemoryDescriptor.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSNumber.h>
extern "C" IOMemoryDescriptor *native_legacy_surface_descriptor(OSObject *);
extern "C" OSObject *native_legacy_surface_create(OSObject *,void *,OSDictionary *);
extern "C" IOReturn native_legacy_surface_allocate(OSObject *);
extern "C" uint64_t native_legacy_surface_width(OSObject *),native_legacy_surface_height(OSObject *);
extern "C" uint64_t native_legacy_surface_stride(OSObject *);
extern "C" uint32_t native_legacy_surface_format(OSObject *),native_legacy_surface_planes(OSObject *);
extern "C" OSObject *native_legacy_default_surface_create(OSObject *root,uint32_t width,uint32_t height) {
    if(!root || !width || !height || width>16384 || height>16384)return nullptr;
    const uint64_t stride=(uint64_t(width)*4+127)&~uint64_t(127);
    const uint64_t bytes=(stride*height+4095)&~uint64_t(4095);
    OSDictionary *properties=OSDictionary::withCapacity(6);
    if(!properties)return nullptr;
    const char *keys[]={"IOSurfaceWidth","IOSurfaceHeight","IOSurfaceBytesPerRow",
                        "IOSurfaceBytesPerElement","IOSurfacePixelFormat","IOSurfaceAllocSize"};
    const uint64_t values[]={width,height,stride,4,0x42475241,bytes};
    bool valid=true;
    for(unsigned i=0;i<6 && valid;++i) {
        OSNumber *number=OSNumber::withNumber(values[i],64);
        valid=number && properties->setObject(keys[i],number);
        if(number)number->release();
    }
    OSObject *surface=valid?native_legacy_surface_create(root,nullptr,properties):nullptr;
    properties->release();
    if(!surface){printf("sheng-fb: default surface factory failed\\n");return nullptr;}
    IOReturn status=native_legacy_surface_allocate(surface);
    IOMemoryDescriptor *memory=native_legacy_surface_descriptor(surface);
    valid=status==kIOReturnSuccess && memory && memory->getLength()>=bytes &&
          native_legacy_surface_width(surface)==width && native_legacy_surface_height(surface)==height &&
          native_legacy_surface_stride(surface)==stride && native_legacy_surface_format(surface)==0x42475241 &&
          native_legacy_surface_planes(surface)==0;
    printf("sheng-fb: default surface %p status 0x%x valid %u %ux%u stride %llu bytes %llu\\n",
           surface,status,valid,width,height,stride,bytes);
    if(!valid){surface->release();return nullptr;}
    return surface;
}
extern "C" uint64_t native_legacy_surface_allocation(OSObject *surface) {
    IOMemoryDescriptor *memory=native_legacy_surface_descriptor(surface);return memory?memory->getLength():0;
}
// The board diagnostic page is not drawn on iPadOS 27: the keystore service's extension rows go nowhere.
extern "C" {char boot_progress_ext[8][48];}
// No boot progress animation runs on iPadOS 27: the scanout is always free and no pulse anchors to the framebuffer.
extern "C" int boot_progress_prepare_scanout(void) {return 1;}
extern "C" void boot_progress_cancel_scanout(void) {}
extern "C" void boot_progress_stage(const char *) {}
extern "C" int boot_progress_pulse_anchor(uintptr_t,uint64_t,unsigned,unsigned,unsigned) {return 0;}
''')
compile_cpp(support, OUT / 'LegacyDisplaySupport27.o')
# The keystore state service (AppleKeyStoreState) and its probe, unchanged from iPadOS 17.
keystore_source = VENDORED / 'KeyStoreProbe.cpp'
compile_cpp(keystore_source, OUT / 'KeyStoreProbe.o')
print(run(['python3', ROOT / 'scripts/build-arm-driver.py', 'NativeKeyStoreEvents'], text=True), end='')
keyevents = ROOT / 'build/apple-key-store-state'
keyevents_late = keyevents / 'NativeKeyStoreEvents.late.o'
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_NativeKeyStoreEvents.cpp',
     keyevents / 'NativeKeyStoreEvents.o', keyevents_late])
print(run(['python3', ROOT / 'scripts/build-arm-driver.py', 'NativeGOPPresenter'], text=True), end='')
gop = ROOT / 'build/native-gop-presenter'
gop_late = gop / 'NativeGOPPresenter.late.o'
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_NativeGOPPresenter.cpp',
     gop / 'NativeGOPPresenter.o', gop_late])
# X910: no board drivers yet. Their probe entries (called by native_legacy_display_late_probe) are empty.
stubs = VENDORED / 'X910Display27Stubs.cpp'
compile_cpp(stubs, OUT / 'X910Display27Stubs.o')
# GPU power, GMU and the Metal accelerator publication (sheng-gpu-power, sheng-gpu-metal): sheng's GpuPowerProbe, unchanged (kits/x910 is
# the vendored sheng package), with the include paths sheng's recipe gives it. Same SoC: the GMU/RSC/OPP values are SoC-level.
board_dir = OUT / 'board'
board_dir.mkdir(exist_ok=True)
gpu_power = ROOT / 'kits/x910/GpuPowerProbe.cpp'
compile_cpp(gpu_power, board_dir / 'GpuPowerProbe.o',
            tuple(x for d in ('drivers/Adreno740', 'kits/ArmSmmu4K', 'kits/AdrenoFirmware', 'kits/AdrenoPM4', 'kits/Sm8550Platform', 'kits/x910')
                  for x in ('-I', str(ROOT / d))))
# touch1: keyboard, buttons and touch. sheng's recipe gets NativeHidInput.o from scripts/build-sheng-source-drivers.py, which also builds
# sheng's Novatek SPI touch, its firmware blob and its UFS driver; X910 compiles only NativeHidInput, with the same headers and flags
# (helpers of that script and of prepare-storage-headers.py, as the X910 storage builder does).


def helper(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


source_drivers = helper('x910_source_drivers', ROOT / 'scripts/build-sheng-source-drivers.py')
storage_headers = helper('x910_storage_headers', ROOT / 'scripts/prepare-storage-headers.py')
HID_OUT = OUT / 'hid'
shutil.rmtree(HID_OUT, ignore_errors=True)
HID_OUT.mkdir(parents=True)
hid_family = ROOT / 'refer/IOHIDFamily'
# The pins of profiles/os/ipados-27.0.1-24A446/profile.toml (IOHIDFamily-2238.120.5, IOStorageFamily-337.100.1).
storage_headers.pinned_source(hid_family, 'e31e90a24c27ad6cbe981650d12a1a4124065b03')
header_report = storage_headers.prepare(ROOT / 'refer/IOStorageFamily', '7edb88fbae296fb7c8ce2f64e115e116e566d51c', HID_OUT / 'headers')
hid_include = HID_OUT / 'headers/include'
for source_dir, relative in ((hid_family / 'IOHIDFamily', 'IOKit/hid'), (hid_family / 'IOHIDSystem/IOKit/hidsystem', 'IOKit/hidsystem')):
    destination = hid_include / relative
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(source_dir.glob('*.h')):
        shutil.copyfile(path, destination / path.name)
hid_sdk_kernel = Path(header_report['sdk']) / 'System/Library/Frameworks/Kernel.framework/Versions/A/Headers'
hid_source = VENDORED / 'NativeHidInput.cpp'
hid_object = HID_OUT / 'NativeHidInput.o'
hid_command = source_drivers.compile_command(r, hid_source, hid_object, ['-I', str(hid_include), '-idirafter', str(hid_sdk_kernel)],
                                             ['-I', str(ROOT / '.cache/xnu-work/osfmk'), '-DNATIVE_HID_SOURCE_API=1'])
(HID_OUT / 'NativeHidInput.command.json').write_text(json.dumps(hid_command, indent=2) + '\n')
hid_result = subprocess.run(hid_command, cwd=r['directory'], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
(HID_OUT / 'NativeHidInput.log').write_text(hid_result.stdout)
require(not hid_result.returncode, 'NativeHidInput.cpp: compile failed\n' + hid_result.stdout[-5000:])
kernel_target.check_object(hid_object.read_bytes(), 'NativeHidInput.cpp')
# From here to input_objects: sheng's build-gop-legacy-display-27.py (965460a) lines 387-470, unchanged but for the object path.
hid_abi = json.loads(Path(__file__).resolve().with_name('hid-device-24A446.json').read_text())
require(hid_abi['kernelcache_sha256'] == abi['kernelcache_sha256'], 'HID fixture of the same 24A446 kernelcache')
hid_slots = [(int(t, 16), int(d, 16)) for t, d in hid_abi['slots']]
hid_pure = {i for i, (t, _) in enumerate(hid_slots) if t == slots[214][0]}


def object_symbols(data):
    commands = macho(data)['commands']
    st = next(p for c, p, _ in commands if c == 2)
    sy, count, strings, _ = struct.unpack_from('<4I', data, st + 8)
    found = []
    for i in range(count):
        ix, kind, _, _, va = struct.unpack_from('<IBBHQ', data, sy + i * 16)
        found.append((data[strings + ix:data.index(b'\0', strings + ix)].decode(), va, kind))
    return found


def object_vtable(data, found, name, count):
    """[(symbol, signed word)] of the first count entries of vtable name (authenticated pointer relocations)."""
    va = next(v for n, v, _ in found if n == name)
    entries = {}
    for segment in macho(data)['segments']:
        for sec in segment['sections']:
            if sec['va'] <= va < sec['va'] + sec['size']:
                ro, rc = struct.unpack_from('<2I', data, sec['command_offset'] + 56)
                for i in range(rc):
                    offset, bits = struct.unpack_from('<2I', data, ro + i * 8)
                    if bits >> 27 & 1 and bits >> 25 & 3 == 3 and bits >> 28 == 11:
                        entries[sec['va'] + offset] = (found[bits & 0xffffff][0],
                                                       struct.unpack_from('<Q', data, sec['fileoff'] + offset)[0])
    return [entries.get(va + 16 + i * 8) for i in range(count)]


hid_raw = hid_object.read_bytes()
hid_found = object_symbols(hid_raw)
hid_bindings = {n: int(v, 16) + slide for n, v in hid_abi['bindings'].items()}
by_diversity = {}
for i, (_, d) in enumerate(hid_slots):
    by_diversity.setdefault(d, []).append(i)
hid_vtables = [n for n, _, k in hid_found if n.startswith('__ZTV') and k != 1 and '9MetaClassE' not in n]
# An original method in an owned vtable is bound to the original entry of that slot (a base-class override signs with the
# discriminator of the introducing IOService declaration, so its own name does not identify the slot); any other import by
# the slot whose discriminator its name has.
slot_of = {}
for vt_name in hid_vtables:
    for i, entry in enumerate(object_vtable(hid_raw, hid_found, vt_name, len(hid_slots))):
        if entry and '11IOHIDDevice' in entry[0]:
            require(slot_of.setdefault(entry[0], i) == i, f'{entry[0]}: one slot in every owned vtable')
for name in sorted({n for n, _, k in hid_found if k == 1 and ('11IOHIDDevice' in n)} - set(hid_bindings)):
    if name in slot_of:
        slot = slot_of[name]
    else:
        matches = by_diversity.get(discriminator(name[1:]), [])
        require(len(matches) == 1, f'{name}: one original IOHIDDevice slot with its discriminator')
        slot = matches[0]
    require(slot not in hid_pure, f'{name}: not an abstract original slot')
    hid_bindings[name] = hid_slots[slot][0] + slide
for vt_name in hid_vtables:
    entries = object_vtable(hid_raw, hid_found, vt_name, len(hid_slots))
    require(all(entries), f'{vt_name}: at least the {len(hid_slots)} IOHIDDevice entries')
    for i, (name, word) in enumerate(entries):
        require(word >> 63 and word >> 48 & 1 and word >> 49 & 3 == 0 and (word >> 32) & 0xffff == hid_slots[i][1],
                f'{vt_name} slot {i} ({name}) signed with the original diversity {hid_slots[i][1]:#x}')
        if '11IOHIDDevice' in name:
            require(hid_bindings.get(name) == hid_slots[i][0] + slide, f'{vt_name} slot {i} ({name}) is the original entry')
HID_DATA = {'__ZN11IOHIDDevice10gMetaClassE', '__ZTV11IOHIDDevice'}
hid_text, hid_addresses = '.text\n.p2align 2\n', ''
for name, va in sorted(hid_bindings.items()):
    if name in HID_DATA:
        hid_addresses += f'.globl {name}\n.set {name}, {va:#x}\n'
    else:
        hid_addresses += f'.globl {name}.original\n.set {name}.original, {va:#x}\n'
        hid_text += f'.globl {name}\n{name}:\n bti c\n b {name}.original\n'
(OUT / 'hid-bindings.S').write_text(hid_text)
(OUT / 'hid-addresses.S').write_text(hid_addresses)
for stem in ('hid-bindings', 'hid-addresses'):
    run(['xcrun', 'clang', '-target', TRIPLE, '-isysroot', sdk, '-c', OUT / (stem + '.S'), '-o', OUT / (stem + '.o')])
hid_late = OUT / 'NativeHidInput.late.o'
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_NativeHidInput.cpp',
     hid_object, hid_late])
hid_probe = ROOT / 'kits/x910/HidInputProbe.cpp'
compile_cpp(hid_probe, OUT / 'HidInputProbe.o')
# sheng's PMIC buttons, unchanged (the 17 X910 ran the same file; here its own sheng-buttons=1 gate is kept). It defines the
# native_buttons_set_sink that NativeHidInput imports weakly: a static kernel link cannot leave that import undefined.
# CPU frequency (sheng-cpufreq=<n>): sheng's CpuFreqProbe, unchanged (SoC-level, as on the X910 iPadOS 17).
cpufreq = ROOT / 'kits/x910/CpuFreqProbe.cpp'
compile_cpp(cpufreq, board_dir / 'CpuFreqProbe.o')
# Display controller probe (sheng-dpu=1/2 read-only, 3 rewrites the same address): sheng's DisplayTimingProbe, unchanged (SM8550 MDSS/DPU).
dpu = ROOT / 'kits/x910/DisplayTimingProbe.cpp'
compile_cpp(dpu, board_dir / 'DisplayTimingProbe.o')
buttons = ROOT / 'kits/x910/ButtonProbe.cpp'
compile_cpp(buttons, board_dir / 'ButtonProbe.o')
# The X910 GT9916 contact source: defines native_touch_probe, native_touch_set_sink and the native_touch_* seqlock NativeHidInput reads.
touch = VENDORED / 'X910TouchProbe.cpp'
compile_cpp(touch, board_dir / 'X910TouchProbe.o', ('-I', str(ROOT / 'kits/x910')))   # SmmuBypass.h
input_objects = [hid_late, OUT / 'hid-bindings.o', OUT / 'hid-addresses.o', OUT / 'HidInputProbe.o', board_dir / 'ButtonProbe.o',
                 board_dir / 'X910TouchProbe.o', board_dir / 'CpuFreqProbe.o', board_dir / 'DisplayTimingProbe.o']
# wifi1: WiFi (sheng-wifi=5), sheng's recipe unchanged: WifiProbe (WCN7850 power, PCIe0, MSI, the 128 MiB DMA window of the X910
# ShengUfs fork), WifiNet (en0/Apple80211, late classes), MhiBoot, QcomRpmh and the mainline ath12k/mac80211/cfg80211 objects of
# Ath12kWifi (vendored, drivers/Ath12kWifi). The X910 WCN7850 path is sheng's (PCIe0, WLAN_EN GPIO 80, PERST# 94, WAKE# 96: the
# owner's Ubuntu port DTS sm8550-samsung-gts9uwifi.dts). Firmware comes from the Data addon (storage/WifiFirmware.c).
WIFI = Path(os.environ.get('ATH12K_WIFI_DIR') or DEVICE / 'drivers/Ath12kWifi')
require((WIFI / 'include/nw_abi.h').exists(), 'Ath12kWifi module directory')
wifi_probe = ROOT / 'kits/x910/WifiProbe.cpp'
compile_cpp(wifi_probe, board_dir / 'WifiProbe.o', ('-I', str(WIFI / 'include')))
wifi_net = ROOT / 'kits/x910/WifiNet.cpp'
compile_cpp(wifi_net, board_dir / 'WifiNet.o', ('-I', str(WIFI / 'include')))
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_WifiNet.cpp',
     board_dir / 'WifiNet.o', board_dir / 'WifiNet.late.o'])
wifi_objects = [board_dir / 'WifiProbe.o', board_dir / 'WifiNet.late.o']
for stem in ('MhiBoot', 'QcomRpmh'):
    compile_c(ROOT / 'kits/x910' / (stem + '.c'), board_dir / (stem + '.o'))
    wifi_objects.append(board_dir / (stem + '.o'))
wifi_objects += [Path(line.split(' ', 1)[1]) for line in run(['python3', ROOT / 'scripts/build-ath12k-wifi.py', WIFI, board_dir / 'ath12k-wifi'],
                                                             text=True).splitlines() if line.startswith('OBJ ')]
input_objects += wifi_objects
# X910 battery (x910-battery): package/X910Battery.cpp (SM5714 fuel gauge over GENI SE8 of the I2C master hub, as the owner's Ubuntu
# port) with sheng's GeniI2c.c; its IOPMPowerSource class registers late, as WifiNet's. It defines sheng_battery_probe (the stub is gone).
battery = ROOT / 'kits/x910/X910Battery.cpp'
compile_cpp(battery, board_dir / 'X910Battery.o')
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_X910Battery.cpp',
     board_dir / 'X910Battery.o', board_dir / 'X910Battery.late.o'])
compile_c(ROOT / 'kits/x910/GeniI2c.c', board_dir / 'GeniI2c.o')
input_objects += [board_dir / 'X910Battery.late.o', board_dir / 'GeniI2c.o']
# bl1: panel brightness (x910-backlight=1): package/X910Backlight.cpp, DCS 0x51 over the DSI command DMA with sheng's AppleARMBacklight
# publication; its class registers late, as X910Battery's. It defines sheng_backlight_probe (the stub is gone).
backlight = ROOT / 'kits/x910/X910Backlight.cpp'
compile_cpp(backlight, board_dir / 'X910Backlight.o')
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_X910Backlight.cpp',
     board_dir / 'X910Backlight.o', board_dir / 'X910Backlight.late.o'])
input_objects += [board_dir / 'X910Backlight.late.o']
# audio1: the audio DSP (sheng-adsp; =1 surveys only), sheng's AdspProbe with the X910 ADSP/SLPI carveout (Samsung: 0x59b4000, the
# owner's Ubuntu DTS) and its GLINK/SMEM/SMP2P/QMP/QRTR/MDT/FAT objects; the firmware reader goes through the VFS (BSD flags), as sheng.
compile_cpp(ROOT / 'kits/x910/AdspProbe.cpp', board_dir / 'AdspProbe.o')
adsp_objects = [board_dir / 'AdspProbe.o']
# dsi1: the DSI controller probe (x910-dsi=1, read-only), for the brightness service to come.
compile_cpp(ROOT / 'kits/x910/DsiProbe.cpp', board_dir / 'DsiProbe.o')
adsp_objects.append(board_dir / 'DsiProbe.o')
# ddr1: the DDR/LLCC bandwidth vote (x910-ddr-vote=N) through the apps RSC, with QcomRpmh (already among the WiFi objects).
compile_cpp(ROOT / 'kits/x910/DdrVoteProbe.cpp', board_dir / 'DdrVoteProbe.o')
adsp_objects.append(board_dir / 'DdrVoteProbe.o')
# amp1: the CS35L45 speaker amplifiers on hub I2C SE6 (x910-amp=1..3), with the battery driver's GeniI2c.
compile_cpp(ROOT / 'kits/x910/X910Speakers.cpp', board_dir / 'X910Speakers.o')
adsp_objects.append(board_dir / 'X910Speakers.o')
# bt1: the WCN7850 Bluetooth UART probe (x910-bt=1 read only, =2 power, UART on QUP SE14, HCI version requests).
compile_cpp(ROOT / 'kits/x910/X910Bluetooth.cpp', board_dir / 'X910Bluetooth.o')
adsp_objects.append(board_dir / 'X910Bluetooth.o')
# rot1: FastRPC to the audio DSP (x910-fastrpc=1 channel only, =2 SMMU bypass + sensors domain attach), toward auto-rotation.
compile_cpp(ROOT / 'kits/x910/X910FastRpc.cpp', board_dir / 'X910FastRpc.o')
adsp_objects.append(board_dir / 'X910FastRpc.o')
# iris1: the video core (x910-iris=1..3: power, firmware through PAS, HFI system init), stage 1 of hardware video decode.
compile_cpp(ROOT / 'kits/x910/X910Iris.cpp', board_dir / 'X910Iris.o')
# iris2: its IOService and user client classes register late (x910-iris=4), as X910Battery's.
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_X910Iris.cpp',
     board_dir / 'X910Iris.o', board_dir / 'X910Iris.late.o'])
adsp_objects.append(board_dir / 'X910Iris.late.o')
# clk1: the measured core clock (x910-cpu-clock=1).
compile_cpp(ROOT / 'kits/x910/X910CpuClockProbe.cpp', board_dir / 'X910CpuClockProbe.o')
adsp_objects.append(board_dir / 'X910CpuClockProbe.o')
# audio1: sheng's speaker path (sheng-audio) adapted to the X910 (AudioProbe.cpp X910 notes: X910Speakers' CS35L45 instead of the
# CS35L43, PRIMARY MI2S, the period buffer in the loader's low DMA block), its IOKit service for the audio server plug-in (registered
# late, as the battery's) and the GPR/AudioReach encoders. It defines sheng_audio_probe (the stub is gone).
compile_cpp(ROOT / 'kits/x910/AudioProbe.cpp', board_dir / 'AudioProbe.o')
adsp_objects.append(board_dir / 'AudioProbe.o')
compile_cpp(ROOT / 'kits/x910/ShengAudioService.cpp', board_dir / 'ShengAudioService.o')
run([llvm / 'llvm-objcopy', '--remove-section=__DATA,__mod_init_func', '--globalize-symbol=__GLOBAL__sub_I_ShengAudioService.cpp',
     board_dir / 'ShengAudioService.o', board_dir / 'ShengAudioService.late.o'])
adsp_objects.append(board_dir / 'ShengAudioService.late.o')
for stem in ('ShengGpr', 'ShengAudioReach', 'ShengCs35l43'):
    compile_c(ROOT / 'kits/x910' / (stem + '.c'), board_dir / (stem + '.o'))
    adsp_objects.append(board_dir / (stem + '.o'))
for stem in ('QcomMdt', 'FatVolume', 'QcomQrtr', 'ShengQrtr', 'QcomSmem', 'QcomSmp2p', 'QcomGlink', 'QcomQmp'):
    compile_c(ROOT / 'kits/x910' / (stem + '.c'), board_dir / (stem + '.o'))
    adsp_objects.append(board_dir / (stem + '.o'))
compile_c(ROOT / 'kits/x910/AdspFirmware.c', board_dir / 'AdspFirmware.o', 'bsd/DEVELOPMENT/kern_exec.o.json')
adsp_objects.append(board_dir / 'AdspFirmware.o')
input_objects += adsp_objects
print(f'WiFi: {len(wifi_objects)} objects')
print(f'HID: {len(hid_bindings)} original IOHIDDevice bindings, vtables {hid_vtables} match the original diversities')
archive = OUT / 'libNativeLegacyDisplay.late.a'
archive.unlink(missing_ok=True)
run(['xcrun', 'ar', 'rcs', archive, late, OUT / 'original-bindings.o', OUT / 'original-addresses.o', OUT / 'LegacyDisplayProbe.o',
     OUT / 'LegacyDisplaySupport27.o', gop_late, OUT / 'KeyStoreProbe.o', keyevents_late, OUT / 'X910Display27Stubs.o', board_dir / 'GpuPowerProbe.o',
     *input_objects])
sources = [ROOT / 'drivers/GopFramebuffer/NativeLegacyDisplay.cpp', ROOT / 'drivers/GopFramebuffer/NativeLegacyRequest.h',
           ROOT / 'drivers/GopFramebuffer/NativeGOPPresenter.cpp', ROOT / 'drivers/GopFramebuffer/NativeGOPWire.h',
           ROOT / 'drivers/GopFramebuffer/NativeHalfCodes.h', source, stubs, gpu_power,
           ROOT / 'scripts' / ABI_PATH.name, keystore_source, ROOT / 'drivers/AppleKeyStoreState/NativeKeyStoreEvents.cpp',
           ROOT / 'scripts/hid-device-24A446.json', hid_source, hid_probe, buttons, touch, cpufreq, dpu, ROOT / 'kits/x910/SmmuBypass.h', battery, backlight]
(OUT / 'build-report.json').write_text(json.dumps(dict(
    source_sha256={str(p.relative_to(ROOT)): sha(p) for p in sources}, generated_abi_sha256=sha(OUT / 'OriginalLegacyFramebufferABI.h'),
    kernelcache_sha256=abi['kernelcache_sha256'], compiled_object_sha256=sha(obj), archive_sha256=sha(archive),
    bindings={n: hex(v) for n, v in bindings.items()}, virtual_entries=len(slots), owned_entries=owned,
    inherited_native_entries=native, original_bindings='fixed-collection-addresses', original_instructions_modified=False,
    x910_board_drivers='GpuPowerProbe, CpuFreqProbe, DisplayTimingProbe, ButtonProbe, HidInputProbe, NativeHidInput (sheng, unchanged); X910TouchProbe (GT9916); '
                       'the rest stubbed (display/X910Display27Stubs.cpp)',
    hid_bindings={n: hex(v) for n, v in hid_bindings.items()}, hid_vtables=hid_vtables), indent=2) + '\n')
print(f'Built the X910 owned Legacy backend on the iPadOS 27 class: {len(owned)} owned, {len(native)} native, {len(bindings)} original bindings')
