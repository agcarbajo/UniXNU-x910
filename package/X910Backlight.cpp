// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (bl1): panel brightness for iPadOS over the DSI command DMA. Boot argument x910-backlight=1.
//
// Panel side: the ANA38407 AMOLED takes its brightness as DCS 0x51 (display brightness) with an 11-bit value 0..0x7ff, as the owner's
// Ubuntu panel driver (sources/ubuntu-x910-ref panel-samsung-ana38407.c) and Samsung's own power-on sequence write it. The write goes
// out as the topaz port sends its DCS commands (sources/ios-topaz 0104/0106/0107, msm's dsi_host.c dsi_cmd_dma_add/dsi_cmd_dma_tx):
// the packet in MSM's memory format (length low, length high, data type 0x39 = DCS long write, flags last|long; payload 0x51 hi lo;
// 0xff padding to a word) sits in a contiguous buffer below 4 GiB (the display SMMU bank keeps 0x80000000..0xffffffff identity-mapped
// for the boot loader's scanout: drivers/ShengUfs/NativeUfs.cpp), DMA_BASE/DMA_LEN point at it, TRIG_CTRL selects the software DMA
// trigger, TRIG_DMA starts it and INTR_CTRL bit 0 (CMD_DMA_DONE) says it went out; CMD_DMA_CTRL and TRIG_CTRL are put back after each
// write. DSI0 is at 0xae94000 and, DSI 6G, every documented register offset sits 4 bytes later (DsiProbe.cpp). The UEFI left the link
// in command mode with the panel on, so nothing here enables or configures the controller.
//
// iOS side: exactly sheng's AppleARMBacklight.cpp. CoreBrightness (backboardd) finds a service with backlight-control = true that
// conforms to AppleARMBacklight (the service answers that conformance: impersonate()), reads IODisplayParameters brightness
// {min, max, value} and sets {brightness, FadePeriod (16.16 s)} through setProperties (the grant patch lets backboardd do so).
// setProperties only records the newest request; the service's own work loop steps a fade every 16 ms and writes one DCS packet per
// step that changes the level, waiting at most 20 ms for the DMA. A request of 0 is sent as 0 (the display sleeping); any other level
// is kept at kMinOn or above so the slider's left end stays visible.
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOWorkLoop.h>
#include <IOKit/IOTimerEventSource.h>
#include <IOKit/IOPlatformExpert.h>
#include <libkern/OSKextLib.h>
#include <libkern/c++/OSNumber.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSCollectionIterator.h>
#include <libkern/c++/OSSymbol.h>
#include <mach/kmod.h>
#include <pexpert/pexpert.h>

extern kmod_info_t g_kernel_kmod_info;
extern "C" void x910_backlight_static_init(void) __asm__("__GLOBAL__sub_I_X910Backlight.cpp");
// drivers/ShengUfs/NativeUfs.cpp: points slot N of the display SMMU bank's window at pages, answering the 32-bit address the display (and the
// DSI command DMA, same mdss stream) fetches from; 0 while the bank is not translating yet. Slot 4 is reserved for this packet (bl2).
extern "C" uint32_t native_ufs_dpu_map(unsigned slot, const uint64_t *pages, unsigned count) __attribute__((weak_import));

// storage/BootLog.c prints these as sheng's "L" rows (same slots, X910 meanings): [0] stage (1 DSI mapped, 2 buffer ready, 3 published,
// 4 published as AppleARMBacklight; negative: the step that failed), [1] brightness requests, [2] last level written, [3] CTRL at start,
// [4] TRIG_CTRL at start, [5] DMA writes with no completion, [6] INTR_CTRL after the last write, [7] CMD_DMA_CTRL at start, [8] INTR_CTRL
// at start, [9] last error, [10] DMA writes completed, [11] fade steps, [12] buffer physical address (low 32 bits), [13] steps that kept
// the level, [14] CLK_CTRL at start, [15] DMA writes attempted. native_backlight_request: [0] last level asked for, [1] its fade ms,
// [2] request timer runs, [3] fades begun, [4] writes while the display is off (level 0), [5] last STATUS0.
extern "C" {volatile int32_t native_backlight_stats[16]; volatile int32_t native_backlight_request[6];}
// bl3: setProperties calls seen (any key) and the first keys, as "class:key key ..." for BootLog's "L keys" row.
extern "C" {volatile uint32_t native_backlight_calls; char native_backlight_keys[96];}

namespace {
constexpr uint64_t kDsi0 = 0xae94000, kDsiBytes = 0x400;
constexpr uint32_t kShift = 4;   // DSI 6G: documented offset + 4
constexpr uint32_t kCtrl = 0x000, kStatus0 = 0x004, kCmdDmaCtrl = 0x038, kDmaBase = 0x044, kDmaLen = 0x048, kTrigCtrl = 0x080, kTrigDma = 0x08c,
    kIntrCtrl = 0x10c, kClkCtrl = 0x118;
constexpr uint32_t kDmaLowPower = 1u << 26, kDmaFromMemory = 1u << 28, kDmaDone = 1u << 0, kTriggerSw = 4;
constexpr uint32_t kMaxLevel = 0x7ff, kMinOn = 16, kStepMs = 16, kDoneWaitUs = 20000, kPollUs = 100, kMaxNits = 600;
// bl9: the panel maximum in 16.16 nits for brightness-nits, from /backlight user-accessible-max-nits (1000 nits on iPad17,3).
uint64_t gMaxNits16 = 1000ull << 16;
// bl12: CoreBrightness's nits (16.16) to the panel's DCS 0x51 level. The panel's light is about linear in the level (bl13: camera
// luminance 7.7/95/155/219 at DCS 128/512/1024/2047), CoreBrightness's slider spans 2..~1000 nits with 140 at its middle; a straight line
// over 1000 nits left the middle dim (DCS ~286), one over 500 saturated from 0.7 of the slider. level = 2047 * (nits / max)^0.75 keeps
// the whole slider useful and the middle readable (140 nits -> ~470, 38 -> ~176, 493 -> ~1200).
constexpr uint64_t kLowLevel = 64;
static uint64_t isqrt64(uint64_t x) {
    uint64_t r = 0, bit = 1ull << 62;
    while (bit > x) bit >>= 2;
    while (bit) { if (x >= r + bit) {x -= r + bit; r = (r >> 1) + bit;} else r >>= 1; bit >>= 2; }
    return r;
}
static uint64_t nitsToLevel(uint64_t nits16) {
    if (!nits16) return 0;
    if (nits16 >= gMaxNits16) return kMaxLevel;
    const uint64_t f = (nits16 << 20) / gMaxNits16;          // x in Q20
    const uint64_t s = isqrt64(f << 20);                      // x^0.5 in Q20
    const uint64_t q = isqrt64(s << 20);                      // x^0.25 in Q20
    const uint64_t p = (s * q) >> 20;                         // x^0.75 in Q20
    // bl13: a floor for the slider's lower fifth (use12t: 0.05-0.2 gave DCS 19-47, the panel nearly dark below ~100).
    return kLowLevel + ((p * (kMaxLevel - kLowLevel) + (1u << 19)) >> 20);
}

struct Window {IOMemoryMap *map; volatile uint32_t *va;};
Window gDsi;
IOBufferMemoryDescriptor *gBuffer;
uint8_t *gPacket;
uint64_t gPacketPhys;
// The newest brightness asked for: goal << 16 | fade milliseconds, with bit 63 set while the work loop has not taken it.
volatile uint64_t gRequest;

bool mapWindow(Window &w, uint64_t base, uint64_t size) {
    IODeviceMemory *memory = IODeviceMemory::withRange(base, size);
    w.map = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache) : nullptr;
    if (memory) memory->release();
    w.va = w.map ? reinterpret_cast<volatile uint32_t *>(w.map->getVirtualAddress()) : nullptr;
    return w.va != nullptr;
}
uint32_t rd(uint32_t reg) {return gDsi.va[(reg + kShift) / 4];}
void wr(uint32_t reg, uint32_t value) {
    __asm__ volatile("dsb sy" ::: "memory");
    gDsi.va[(reg + kShift) / 4] = value;
    __asm__ volatile("dsb sy" ::: "memory");
}
void fail(int step, int error) {native_backlight_stats[9] = error; native_backlight_stats[0] = -step;}
void bump(int index) {native_backlight_stats[index] = native_backlight_stats[index] + 1;}

// One DCS long write of `length` payload bytes through the command DMA; true when the controller reported it done.
uint32_t gPacketIova;
bool dcsWrite(const uint8_t *payload, uint32_t length) {
    if (!gPacket || length > 56) return false;
    if (!gPacketIova) {
        const uint64_t page = gPacketPhys;
        gPacketIova = native_ufs_dpu_map(4, &page, 1);
        native_backlight_stats[13] = (int32_t)gPacketIova;
        if (!gPacketIova) {bump(5); return false;}   // the display bank is not translating yet: the next step tries again
    }
    const uint32_t size = (4 + length + 3) & ~3u;
    for (unsigned k = 0; k < 64; ++k) gPacket[k] = 0xff;
    gPacket[0] = (uint8_t)length; gPacket[1] = (uint8_t)(length >> 8); gPacket[2] = 0x39; gPacket[3] = 0xc0;
    for (unsigned k = 0; k < length; ++k) gPacket[4 + k] = payload[k];
    __asm__ volatile("dsb sy" ::: "memory");
    __asm__ volatile("dc civac, %0" :: "r"(gPacket) : "memory");
    __asm__ volatile("dsb sy" ::: "memory");
    bump(15);
    const uint32_t trig = rd(kTrigCtrl), dma = rd(kCmdDmaCtrl);
    if ((trig & 7) != kTriggerSw) wr(kTrigCtrl, (trig & ~7u) | kTriggerSw);
    wr(kIntrCtrl, rd(kIntrCtrl) | kDmaDone);                       // clear a stale completion
    wr(kDmaBase, gPacketIova);
    wr(kDmaLen, size);
    wr(kCmdDmaCtrl, (dma | kDmaFromMemory) & ~kDmaLowPower);        // from memory, high speed
    wr(kTrigDma, 1);
    bool done = false;
    for (unsigned waited = 0; waited < kDoneWaitUs && !done; waited += kPollUs) {
        done = (rd(kIntrCtrl) & kDmaDone) != 0;
        if (!done) IODelay(kPollUs);
    }
    native_backlight_stats[6] = (int32_t)rd(kIntrCtrl);
    native_backlight_request[5] = (int32_t)rd(kStatus0);
    wr(kIntrCtrl, rd(kIntrCtrl) | kDmaDone);
    wr(kCmdDmaCtrl, dma);
    if (trig != rd(kTrigCtrl)) wr(kTrigCtrl, trig);
    if (done) bump(10); else bump(5);
    return done;
}
bool setPanelLevel(uint32_t level) {
    const uint8_t command[3] = {0x51, (uint8_t)(level >> 8), (uint8_t)level};
    const bool done = dcsWrite(command, sizeof command);
    if (done) native_backlight_stats[2] = (int32_t)level;
    return done;
}
}  // namespace

class X910Backlight : public IOService {
    OSDeclareDefaultStructors(X910Backlight)
    void noteKeys(OSDictionary *dictionary) {
        native_backlight_calls = native_backlight_calls + 1;
        OSCollectionIterator *it = OSCollectionIterator::withCollection(dictionary);
        if (!it) return;
        while (const OSSymbol *key = OSDynamicCast(OSSymbol, it->getNextObject())) {
            const size_t used = strnlen(native_backlight_keys, sizeof native_backlight_keys), n = strlen(key->getCStringNoCopy());
            if (used + n + 2 >= sizeof native_backlight_keys) break;
            native_backlight_keys[used] = ' ';
            memcpy(native_backlight_keys + used + 1, key->getCStringNoCopy(), n + 1);
        }
        it->release();
    }
    IOWorkLoop *loop = nullptr;
    IOTimerEventSource *fade = nullptr, *request = nullptr;
    uint32_t level = 0, from = 0, to = 0;
    uint64_t start = 0, period = 0;
    bool published = false;

    static uint64_t now() {return mach_absolute_time();}
    static void requestFired(OSObject *owner, IOTimerEventSource *) {
        X910Backlight *self = static_cast<X910Backlight *>(owner);   // see impersonate()
        if (!self) return;
        native_backlight_request[2] = native_backlight_request[2] + 1;
        const uint64_t taken = __atomic_exchange_n(&gRequest, 0ull, __ATOMIC_ACQUIRE);
        if (taken >> 63) {native_backlight_request[3] = native_backlight_request[3] + 1; self->beginFade((uint32_t)(taken >> 16) & 0xffff, (uint32_t)taken & 0xffff);}
    }
    static void fadeStep(OSObject *owner, IOTimerEventSource *sender) {
        X910Backlight *self = static_cast<X910Backlight *>(owner);   // see impersonate()
        if (!self) return;
        const uint64_t elapsed = now() - self->start;
        uint32_t next = self->to;
        if (elapsed < self->period)
            next = (uint32_t)((int64_t)self->from + ((int64_t)self->to - (int64_t)self->from) * (int64_t)elapsed / (int64_t)self->period);
        bump(11);
        if (next != self->level) {
            if (next == 0) native_backlight_request[4] = native_backlight_request[4] + 1;
            if (setPanelLevel(next)) self->level = next;
        }
        if (self->level != self->to) sender->setTimeoutMS(kStepMs);
    }
    // On the work loop: a fade from the level now shown to goal.
    void beginFade(uint32_t goal, uint32_t milliseconds) {
        fade->cancelTimeout();
        from = level;
        to = goal;
        start = now();
        nanoseconds_to_absolutetime((uint64_t)milliseconds * NSEC_PER_MSEC, &period);
        fadeStep(this, fade);
    }
    void publish(uint32_t value) {
        OSDictionary *brightness = OSDictionary::withCapacity(3), *parameters = OSDictionary::withCapacity(1);
        OSNumber *min = OSNumber::withNumber(0ULL, 32), *max = OSNumber::withNumber(kMaxLevel, 32), *current = OSNumber::withNumber(value, 32);
        if (brightness && parameters && min && max && current) {
            brightness->setObject("min", min); brightness->setObject("max", max); brightness->setObject("value", current);
            parameters->setObject("brightness", brightness);
            setProperty("IODisplayParameters", parameters);
        }
        OSSafeReleaseNULL(min); OSSafeReleaseNULL(max); OSSafeReleaseNULL(current); OSSafeReleaseNULL(brightness); OSSafeReleaseNULL(parameters);
    }
    // The service presents itself as AppleARMBacklight (AppleARMPlatform's class, loaded but without a device on this board): on arm64e
    // getMetaClass answers that metaclass once gImpersonating is set (sheng's AppleARMBacklight.cpp: the vtable is signed, so it is not
    // copied). IOObjectConformsTo and the sandbox both go through getMetaClass; OSDynamicCast to X910Backlight then fails, which is why
    // the event source actions cast statically. The service is never freed.
    static inline const OSMetaClass *gAppleClass = nullptr;
    static inline bool gImpersonating = false;
    bool impersonate() {
        const OSSymbol *name = OSSymbol::withCString("AppleARMBacklight");
        gAppleClass = name ? OSMetaClass::getMetaClassWithName(name) : nullptr;
        OSSafeReleaseNULL(name);
        if (!gAppleClass) return false;
        __atomic_store_n(&gImpersonating, true, __ATOMIC_RELEASE);
        return true;
    }
    // bl8: CoreBrightness's CBBacklightNode reads the backlight configuration (DBVMax/DBVMin, the nits and marketing tables, ...) from
    // the service and its IOService parents (CBIORegistryReader, options 3); the real AppleARMBacklight sits on the /backlight nub, this
    // service on the platform expert, so the node's properties (OSData, as the nub shows them) are copied onto it. CoreBrightness RE,
    // docs/ipados27-x910-plan.md. Counted in native_backlight_stats[15].
    void copyNodeProperties() {
        // bl11: the X910 panel (Samsung ANA38407 OLED) gives about 500 nits at DCS 0x7ff outside HBM, while iPad17,3's /backlight says
        // 1000: with 1000 CoreBrightness's 140 nits default came out at DCS ~286 (14 %), very dim (use10t). The service publishes the
        // panel's own maximum before the node is copied (copied keys never replace one already set), and the calibration and the
        // nits-to-DCS mapping use it.
        IORegistryEntry *node = IORegistryEntry::fromPath("/backlight", IORegistryEntry::getPlane("IODeviceTree"));
        if (!node) {native_backlight_stats[15] = -1; return;}
        OSDictionary *props = node->dictionaryWithProperties();
        OSCollectionIterator *it = props ? OSCollectionIterator::withCollection(props) : nullptr;
        int32_t copied = 0;
        while (it) {
            const OSSymbol *key = OSDynamicCast(OSSymbol, it->getNextObject());
            if (!key) break;
            if (key->isEqualTo("name") || key->isEqualTo("AAPL,phandle") || key->isEqualTo("device_type") || getProperty(key)) continue;
            if (OSObject *value = props->getObject(key)) {setProperty(key, value); copied++;}
        }
        native_backlight_stats[15] = copied;
        if (props) {
            OSData *max = OSDynamicCast(OSData, props->getObject("user-accessible-max-nits"));
            uint32_t v = 0;
            if (max && max->getLength() >= 4) {memcpy(&v, max->getBytesNoCopy(), 4); if (v >= (16u << 16)) gMaxNits16 = v;}
            // bl12: no cap here any more: CoreBrightness's slider still asks up to ~1000 nits (bl13 sweep: slider 0.7 -> 493 nits), so a
            // 500-nit maximum saturated the panel from ~0.7 of the slider (owner: "from half the slider it is already at max").
        }
        OSSafeReleaseNULL(it); OSSafeReleaseNULL(props);
        node->release();
    }
    // bl10: CoreBrightness's display (DisplayCreateWithCapabilitiesAndID) asks the backlight for its calibration
    // ([CBBacklightNode getBacklightCalibration:] -> getBacklightCalibrationParser: reads "backlight-calibration-parameters", a dictionary of
    // lMaxProduct, lMidProduct, lMinProduct, lMaxPanel, lMidPanel, lMinPanel in 16.16 nits plus an optional milliAmps2NitsScaleFactor).
    // Real iPads get it from DCP. Without it the fallback reads the display's nits table before it exists: bl9 (r40, CoreBrightness out of
    // VM mode) crashed backboardd at 102 s (`ldr s2,[x8]`, x8 = 0, DisplayCreateWithCapabilitiesAndID+0x448) and launchd rebooted
    // userspace. Max = the user-accessible maximum this driver maps to DCS 2047, mid 140 nits (LmidProduct of iPad17,3's /backlight),
    // min 2 nits (DCS level ~4 at 1000 nits).
    void publishCalibration() {
        if (getProperty("backlight-calibration-parameters")) return;
        const uint32_t maxNits = (uint32_t)gMaxNits16, midNits = 140u << 16, minNits = 2u << 16;
        const struct {const char *key; uint32_t value;} entries[6] = {{"lMaxProduct", maxNits}, {"lMidProduct", midNits},
            {"lMinProduct", minNits}, {"lMaxPanel", maxNits}, {"lMidPanel", midNits}, {"lMinPanel", minNits}};
        OSDictionary *calibration = OSDictionary::withCapacity(6);
        if (!calibration) return;
        for (const auto &e : entries)
            if (OSNumber *n = OSNumber::withNumber((unsigned long long)e.value, 32)) {calibration->setObject(e.key, n); n->release();}
        setProperty("backlight-calibration-parameters", calibration);
        calibration->release();
    }
public:
    bool startBacklight() {
        loop = IOWorkLoop::workLoop();
        fade = IOTimerEventSource::timerEventSource(this, &X910Backlight::fadeStep);
        request = IOTimerEventSource::timerEventSource(this, &X910Backlight::requestFired);
        if (!loop || !fade || !request) return false;
        if (loop->addEventSource(fade) || loop->addEventSource(request)) return false;
        return true;
    }
    // Publishes the service and lets CoreBrightness find it. The level shown now is not read back from the panel (a DCS read is not
    // implemented); CoreBrightness sets its own saved level at once.
    void publishFirst() {
        published = true;
        level = to = kMaxLevel / 2;
        uint32_t control = 1;
        PE_parse_boot_argn("sheng-backlight-control", &control, sizeof control);
        if (control == 1 && impersonate()) {setProperty("NativeSandboxGrantProcess", "backboardd"); setProperty("backlight-control", true);}
        const bool impersonated = control == 1 && gAppleClass;
        copyNodeProperties();
        publishCalibration();
        publish(level);
        registerService();
        native_backlight_stats[0] = impersonated ? 4 : 3;
    }
    IOReturn setProperties(OSObject *properties) override {
        OSDictionary *dictionary = OSDynamicCast(OSDictionary, properties);
        if (!dictionary) return kIOReturnBadArgument;
        // bl3: every call is counted and its first keys kept (native_backlight_keys, BootLog "L keys" row): bl2 published the service as
        // AppleARMBacklight and nothing ever set brightness in 8 min, so what CoreBrightness sends, if anything, has to be seen first.
        noteKeys(dictionary);
        OSNumber *brightness = OSDynamicCast(OSNumber, dictionary->getObject("brightness"));
        // topaz (sources/ios-topaz 0105): CoreBrightness also sets brightness-nits (16.16 or plain nits) on the backlight service; taken
        // as a level over kMaxNits.
        OSNumber *nits = OSDynamicCast(OSNumber, dictionary->getObject("brightness-nits"));
        if (!brightness && nits) {
            // bl9: CoreBrightness (Display.m) sends signed 16.16 nits; scaled over the panel maximum, rounded, never 0 for a lit panel.
            const int32_t raw = (int32_t)nits->unsigned32BitValue();
            const uint64_t v = raw > 0 ? (uint64_t)raw : 0;
            uint64_t lvl = nitsToLevel(v);
            if (v && !lvl) lvl = 1;
            OSNumber *level = OSNumber::withNumber(lvl, 32);
            if (level) {dictionary->setObject("brightness", level); level->release();}
            brightness = OSDynamicCast(OSNumber, dictionary->getObject("brightness"));
        }
        if (!brightness) return kIOReturnSuccess;
        OSNumber *fadePeriod = OSDynamicCast(OSNumber, dictionary->getObject("FadePeriod"));
        const int32_t requested = (int32_t)brightness->unsigned32BitValue();
        uint32_t goal = requested < 0 ? 0 : (uint32_t)requested > kMaxLevel ? kMaxLevel : (uint32_t)requested;
        if (goal && goal < kMinOn) goal = kMinOn;
        uint64_t milliseconds = fadePeriod ? ((uint64_t)fadePeriod->unsigned32BitValue() * 1000) >> 16 : 0;
        if (milliseconds > 5000) milliseconds = 5000;
        bump(1);
        native_backlight_request[0] = (int32_t)goal;
        native_backlight_request[1] = (int32_t)milliseconds;
        // Handed to the work loop without waiting for it (sheng int-277/278): a newer request replaces one not yet taken.
        __atomic_store_n(&gRequest, 1ull << 63 | (uint64_t)goal << 16 | milliseconds, __ATOMIC_RELEASE);
        request->setTimeoutUS(1);
        publish(goal);
        return kIOReturnSuccess;
    }
};
// OSDefineMetaClassAndStructors(X910Backlight, IOService) with getMetaClass answering the AppleARMBacklight metaclass after impersonate().
X910Backlight::MetaClass X910Backlight::gMetaClass;
const OSMetaClass * const X910Backlight::metaClass = &X910Backlight::gMetaClass;
const OSMetaClass * const X910Backlight::superClass = &IOService::gMetaClass;
X910Backlight::X910Backlight(const OSMetaClass *meta) : IOService(meta) {}
X910Backlight::~X910Backlight() {}
const OSMetaClass *X910Backlight::getMetaClass() const
{
    return __atomic_load_n(&gImpersonating, __ATOMIC_ACQUIRE) && gAppleClass ? gAppleClass : &gMetaClass;
}
OSMetaClassConstructorInit(X910Backlight, IOService, )
OSDefineDefaultStructors(X910Backlight, IOService)

// Replaces the empty sheng_backlight_probe of display/X910Display27Stubs.cpp (called by native_legacy_display_late_probe, before the
// display is published; the UEFI's scanout is still running then, so the DSI link is up).
// bl5 (patch zzzzzzzzzzz-x910-backlight-iomfb): a property set on any registry entry that carries IOMFBBrightnessLevel (16.16 nits,
// CoreBrightness's framebuffer path) or brightness-nits is taken here, as a brightness request on the panel service; the keys are noted
// with an "fb:" prefix. Returns false (the set goes its normal way) when the service is not up or the keys are absent.
X910Backlight *gService;
extern "C" bool x910_backlight_intercept(IORegistryEntry *entry, OSObject *properties) {
    OSDictionary *dictionary = OSDynamicCast(OSDictionary, properties);
    if (!dictionary || !gService) return false;
    OSNumber *level = OSDynamicCast(OSNumber, dictionary->getObject("IOMFBBrightnessLevel"));
    OSNumber *nits = OSDynamicCast(OSNumber, dictionary->getObject("brightness-nits"));
    if (!level && !nits) return false;
    if (entry == gService) return false;
    const size_t used = strnlen(native_backlight_keys, sizeof native_backlight_keys);
    if (used + 4 < sizeof native_backlight_keys) memcpy(native_backlight_keys + used, " fb:", 5);
    uint64_t v = (level ? level : nits)->unsigned64BitValue();
    if (v >= 0x10000) v >>= 16;
    if (v > kMaxNits) v = kMaxNits;
    OSDictionary *request = OSDictionary::withCapacity(1);
    OSNumber *value = OSNumber::withNumber(v * kMaxLevel / kMaxNits, 32);
    if (request && value) {request->setObject("brightness", value); gService->setProperties(request);}
    OSSafeReleaseNULL(value); OSSafeReleaseNULL(request);
    return true;
}
extern "C" void sheng_backlight_probe(void) {
    unsigned enabled = 0;
    if (!PE_parse_boot_argn("x910-backlight", &enabled, sizeof enabled) || enabled != 1 || native_backlight_stats[0]) return;
    if (!mapWindow(gDsi, kDsi0, kDsiBytes)) {fail(1, -12); return;}
    native_backlight_stats[0] = 1;
    native_backlight_stats[3] = (int32_t)rd(kCtrl); native_backlight_stats[4] = (int32_t)rd(kTrigCtrl);
    native_backlight_stats[7] = (int32_t)rd(kCmdDmaCtrl); native_backlight_stats[8] = (int32_t)rd(kIntrCtrl);
    native_backlight_stats[14] = (int32_t)rd(kClkCtrl);
    if (!(rd(kCtrl) & 1)) {fail(2, -5); return;}   // DSI_EN off: the link is not running
    // bl1: inTaskWithPhysicalMask(<4 GiB) answered a page above 4 GiB (every kernel allocation is: NativeUfs.cpp), so the packet page is
    // mapped into the display bank's window instead (slot 4, lazily at the first write: the bank translates only once the scanout is up).
    // bl4: an ordinary cached page (ui2: the uncached, Device-type mapping of bl2/bl3 took the kernel down at the first write, the
    // screen went black and the board rebooted: memset's wide stores on Device memory); the packet is cleaned to the point of
    // coherency before the DMA, as NativeUfs does for the display's page tables.
    gBuffer = IOBufferMemoryDescriptor::inTaskWithOptions(kernel_task,
        (IOOptionBits)kIODirectionInOut | (IOOptionBits)kIOMemoryPhysicallyContiguous, 4096, 4096);
    gPacket = gBuffer ? static_cast<uint8_t *>(gBuffer->getBytesNoCopy()) : nullptr;
    gPacketPhys = gBuffer ? gBuffer->getPhysicalSegment(0, nullptr, kIOMemoryMapperNone) : 0;
    native_backlight_stats[12] = (int32_t)(uint32_t)(gPacketPhys >> 12);
    if (!gPacket || !gPacketPhys || (gPacketPhys & 0xfff) || !&native_ufs_dpu_map) {fail(3, -12); return;}
    native_backlight_stats[0] = 2;
    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) {fail(4, -12); return;}
    x910_backlight_static_init();
    const OSReturn status = OSMetaClass::postModLoad(handle);
    if (status) {fail(4, status); return;}
    X910Backlight *backlight = OSTypeAlloc(X910Backlight);
    if (!backlight || !backlight->init() || !backlight->attach(IOService::getPlatform()) || !backlight->startBacklight()) {
        if (backlight) backlight->release();
        fail(5, -19); return;
    }
    gService = backlight;
    backlight->publishFirst();
}
