// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 FastRPC to the audio DSP, first step toward auto-rotation (boot argument x910-fastrpc). The tablet's accelerometer and gyro
// (ST LSM6DSO) sit on the DSP's own sensor bus; the DSP's sensors protection domain (msm/adsp/sensor_pd) drives them and serves them over
// QMI service 0x190 once it runs. Linux starts that domain with FastRPC (drivers/misc/fastrpc.c fastrpc_init_attach(fl, SENSORS_PD)) on
// the GLINK channel "fastrpcglink-apps-dsp", then hexagonrpcd serves the domain's file reads (sensor configs and registry) as the
// adsp_listener. Facts: x910-payload/rounds/autorotate/FACTS.md; the owner's Ubuntu port reached the accelerometer this way.
//
//  x910-fastrpc=1  register the channel only and count what the DSP does with it (does Samsung's ADSP firmware open it?).
//  x910-fastrpc=2  also: pass-through SMMU mapping for the session's streams (compute-cb@3: 0x1003 mask 0x80, 0x1063, as the audio
//                  driver does for 0x1001/0x1081/0x1061: the hypervisor refuses translating contexts), the invoke buffer in the free part
//                  of the loader's low DMA block (X910UfsDma + 0x22000, 56 KiB: UFS uses the first 136 KiB, audio the last 64 KiB), and
//                  one INIT_ATTACH invoke for the sensors domain (handle 1, scalars (method 0, 1 in-buffer: the caller's tgid), context
//                  id | pd 2). The DSP takes buffer addresses as address | session id << 32 (fastrpc_buf_alloc), session 3.
// Nothing serves the domain's file reads yet (the listener is the next step); [qrtr] shows whether service 0x190 appears anyway.
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IORegistryEntry.h>
#include <libkern/c++/OSData.h>
#include <kern/clock.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>
#include <string.h>
extern "C" {
#include "ShengAdsp.h"
}
#include "TouchBoard.h"
#include "SmmuBypass.h"

extern "C" ShengAdspChannel *sheng_adsp_channel(const char *, uint32_t, uint32_t, int, const ShengAdspClient *, void *) __attribute__((weak_import));
extern "C" int sheng_adsp_send(ShengAdspChannel *, const void *, uint32_t) __attribute__((weak_import));

// [fastrpc] row (storage/BootLog.c): [0] stage (1 channel registered, 2 channel up, 3 SMMU mapped, 4 buffer mapped, 5 attach sent,
// 6 attach answered; negative: the failing step), [1] channel ups, [2] downs, [3] messages in, [4] last message length, [5] SMMU result
// (bit per stream, or an error code << 8), [6] attach return value, [7] ms from the attach to its answer, [8] buffer physical address
// (low 32 bits), [9] sends refused, [10] messages that were not our answer, [11] first word of the last message, [12] context we sent,
// [13] context answered. x910_fastrpc_text: the first bytes of the first two messages in hex.
extern "C" {volatile int32_t x910_fastrpc_stats[16]; char x910_fastrpc_text[96];}

namespace {
constexpr uint64_t kSmmu = TB_APPS_SMMU_BASE;
constexpr uint16_t kStreams[] = {0x1003, 0x1083, 0x1063};
constexpr uint64_t kSession = 3;                  // compute-cb@3
constexpr uint32_t kLowOffset = 0x22000, kLowBytes = 0xe000;
constexpr uint32_t kInitHandle = 1, kSensorsPd = 2, kAttachSc = 0x00010000u;   // FASTRPC_SCALARS(FASTRPC_RMID_INIT_ATTACH, 1, 0)
constexpr uint32_t kMetaBytes = (16 + 8 + 16) * 1 + 8 * 16 + 4 * 64;               // fastrpc_get_meta_size, one scalar
constexpr uint32_t kAlign = 128;

struct __attribute__((packed)) FastRpcMsg {int32_t pid, tid; uint64_t ctx; uint32_t handle, sc; uint64_t addr, size;};
static_assert(sizeof(FastRpcMsg) == 40, "fastrpc_msg");

struct Region {IOMemoryMap *map; uintptr_t va;};
bool mapRegion(uint64_t phys, uint64_t length, Region &r, IOOptionBits cache = kIOMapInhibitCache) {
    IODeviceMemory *m = IODeviceMemory::withRange(phys, length);
    r.map = m ? m->map(kIOMapAnywhere | cache) : nullptr;
    if (m) m->release();
    r.va = r.map ? uintptr_t(r.map->getVirtualAddress()) : 0;
    return r.va != 0;
}
uint32_t smmuRd(void *ctx, unsigned o) {return *reinterpret_cast<volatile uint32_t *>(reinterpret_cast<uintptr_t>(ctx) + o);}
void smmuWr(void *ctx, unsigned o, uint32_t v) {*reinterpret_cast<volatile uint32_t *>(reinterpret_cast<uintptr_t>(ctx) + o) = v; __builtin_arm_dsb(0xf);}
unsigned smmuCode(const char *e) {return e ? (unsigned)(strlen(e) & 0x7f) | 0x80 : 0;}   // a stable non-zero code per message text

ShengAdspChannel *gChannel;
volatile int gUp, gAnswered;
volatile uint64_t gSentCtx;
unsigned gText, gLogged;

void textHex(const uint8_t *b, unsigned n) {
    if (gText && gText + 1 < sizeof x910_fastrpc_text) x910_fastrpc_text[gText++] = ' ';
    for (unsigned i = 0; i < n && gText + 3 < sizeof x910_fastrpc_text; ++i) {
        x910_fastrpc_text[gText++] = "0123456789abcdef"[b[i] >> 4];
        x910_fastrpc_text[gText++] = "0123456789abcdef"[b[i] & 15];
    }
    x910_fastrpc_text[gText] = 0;
}

// DSP thread callbacks: copy and wake, never block.
void onState(void *, int up) {
    if (up) {x910_fastrpc_stats[1] = x910_fastrpc_stats[1] + 1; gUp = 1; if (x910_fastrpc_stats[0] == 1) x910_fastrpc_stats[0] = 2;}
    else {x910_fastrpc_stats[2] = x910_fastrpc_stats[2] + 1; gUp = 0;}
}
void onReceive(void *, const uint8_t *data, uint32_t length) {
    x910_fastrpc_stats[3] = x910_fastrpc_stats[3] + 1;
    x910_fastrpc_stats[4] = int32_t(length);
    if (length >= 4) {uint32_t w; memcpy(&w, data, 4); x910_fastrpc_stats[11] = int32_t(w);}
    if (gLogged < 2) {++gLogged; textHex(data, length > 20 ? 20 : length);}
    if (length >= 12) {
        uint64_t ctx; int32_t retval;
        memcpy(&ctx, data, 8); memcpy(&retval, data + 8, 4);
        if (gSentCtx && (ctx & 0xff0) == (gSentCtx & 0xff0)) {
            x910_fastrpc_stats[13] = int32_t(ctx);
            x910_fastrpc_stats[6] = retval;
            gAnswered = 1;
            return;
        }
    }
    x910_fastrpc_stats[10] = x910_fastrpc_stats[10] + 1;
}

uint64_t lowBlock() {
    uint64_t base = 0, bytes = 0;
    if (IORegistryEntry *map = IORegistryEntry::fromPath("/chosen/memory-map", IORegistryEntry::getPlane("IODeviceTree"))) {
        OSData *range = OSDynamicCast(OSData, map->getProperty("X910UfsDma"));
        if (range && range->getLength() == 16) {memcpy(&base, range->getBytesNoCopy(), 8); memcpy(&bytes, static_cast<const uint8_t *>(range->getBytesNoCopy()) + 8, 8);}
        map->release();
    }
    return base && bytes >= 0x40000 ? base + kLowOffset : 0;
}

// Polled: the callbacks only set flags (a 50 ms step is far below what the DSP takes).
bool waitFor(volatile int &flag, unsigned ms) {
    for (unsigned waited = 0; !flag && waited < ms; waited += 50) IOSleep(50);
    return flag != 0;
}

void fastRpcThread(void *parameter, wait_result_t) {
    const unsigned level = unsigned(uintptr_t(parameter));
    static const ShengAdspClient client = {onState, onReceive};
    gChannel = sheng_adsp_channel("fastrpcglink-apps-dsp", 512, 8, 0, &client, nullptr);
    if (!gChannel) {x910_fastrpc_stats[0] = -1; return;}
    x910_fastrpc_stats[0] = 1;
    if (level < 2) return;
    // The DSP starts 90 s or more after boot (x910-adsp-delay) and opens its channels once its root domain runs.
    if (!waitFor(gUp, 600000)) {x910_fastrpc_stats[0] = -2; return;}
    IOSleep(5000);   // let the DSP's other domains (audio, the service locator) settle first
    Region smmu = {};
    if (!mapRegion(kSmmu, TB_APPS_SMMU_SIZE, smmu)) {x910_fastrpc_stats[0] = -3; return;}
    const uint64_t pa = lowBlock();
    if (!pa || (pa & 0xfff) || pa + kLowBytes > 0x100000000ULL) {x910_fastrpc_stats[0] = -4; return;}
    x910_fastrpc_stats[8] = int32_t(uint32_t(pa));
    {
        struct smmu_io io = {reinterpret_cast<void *>(smmu.va), smmuRd, smmuWr};
        int32_t result = 0;
        for (unsigned i = 0; i < sizeof kStreams / sizeof *kStreams; ++i) {
            struct smmu_plan plan = smmu_plan_bypass(&io, kStreams[i], pa, kLowBytes);
            const char *e = plan.error ? plan.error : smmu_configure_bypass(&io, &plan, kStreams[i]);
            if (!e) result |= 1 << i;
            else if (!(result >> 8)) result |= int32_t(smmuCode(e)) << 8;
        }
        x910_fastrpc_stats[5] = result;
        if (!(result & 1)) {x910_fastrpc_stats[0] = -5; return;}
    }
    x910_fastrpc_stats[0] = 3;
    Region low = {};
    if (!mapRegion(pa, kLowBytes, low)) {x910_fastrpc_stats[0] = -6; return;}
    x910_fastrpc_stats[0] = 4;
    // The invoke buffer (fastrpc_get_args): remote arg {pv, len}, invoke buf {num, pgidx}, phys page {addr, size}, then the fd and crc
    // lists, the argument at the next 128-byte boundary. Low DMA memory maps as Device here: aligned 32-bit stores only.
    volatile uint32_t *w = reinterpret_cast<volatile uint32_t *>(low.va);
    for (uint32_t i = 0; i < 0x1000 / 4; ++i) w[i] = 0;
    const uint32_t argOffset = (kMetaBytes + kAlign - 1) & ~(kAlign - 1);
    const uint64_t pv = uint64_t(low.va) + argOffset, page = (pa + argOffset) & ~0xfffull;
    const uint64_t dspPage = page | kSession << 32;
    const uint32_t tgid = 4910;
    w[0] = uint32_t(pv); w[1] = uint32_t(pv >> 32); w[2] = 4; w[3] = 0;            // rpra[0] = {pv, len 4}
    w[4] = 1; w[5] = 0;                                                           // list[0] = {num 1, pgidx 0}
    w[6] = uint32_t(dspPage); w[7] = uint32_t(dspPage >> 32); w[8] = 0x1000; w[9] = 0;   // pages[0] = {addr, 4096}
    w[argOffset / 4] = tgid;
    __builtin_arm_dsb(0xf);
    FastRpcMsg msg = {};
    msg.pid = 0;                                      // kernel invoke (fastrpc_invoke_send)
    msg.tid = 1;
    msg.ctx = (1u << 4) | kSensorsPd;                 // context id 1, pd
    msg.handle = kInitHandle;
    msg.sc = kAttachSc;
    msg.addr = pa | kSession << 32;
    msg.size = 0x1000;                                // roundup(metalen aligned + 4, PAGE_SIZE)
    gSentCtx = msg.ctx;
    x910_fastrpc_stats[12] = int32_t(msg.ctx);
    uint64_t t0 = 0, t1 = 0;
    clock_get_uptime(&t0);
    if (!sheng_adsp_send || sheng_adsp_send(gChannel, &msg, sizeof msg)) {x910_fastrpc_stats[9] = x910_fastrpc_stats[9] + 1; x910_fastrpc_stats[0] = -7; return;}
    x910_fastrpc_stats[0] = 5;
    if (!waitFor(gAnswered, 20000)) return;   // stage stays 5: no answer
    clock_get_uptime(&t1);
    uint64_t ns = 0;
    absolutetime_to_nanoseconds(t1 - t0, &ns);
    x910_fastrpc_stats[7] = int32_t(ns / 1000000);
    x910_fastrpc_stats[0] = 6;
    // The buffer and the stream mappings stay: the domain keeps using the session (and the listener step reuses both).
}
}

// Called by the late probe (display/LegacyDisplayProbe.cpp native_legacy_display_late_probe).
extern "C" void x910_fastrpc_probe(void) {
    unsigned level = 0;
    if (!PE_parse_boot_argn("x910-fastrpc", &level, sizeof level) || !level || level > 2 || x910_fastrpc_stats[0] || !sheng_adsp_channel) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(fastRpcThread, reinterpret_cast<void *>(uintptr_t(level)), &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else x910_fastrpc_stats[0] = -20;
}
