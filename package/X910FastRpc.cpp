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
#include <sys/sysctl.h>
#include <sys/kauth.h>
#include <IOKit/IOLocks.h>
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
extern "C" {extern volatile int32_t native_qrtr_stats[16]; extern char native_qrtr_text[96];}
extern "C" {extern char native_servloc_text[640];}
extern "C" int x910_pmic_read8(uint32_t sid, uint32_t page, uint8_t reg, uint8_t *value) __attribute__((weak_import));
extern "C" int x910_rpmh_ldo_on(const char *name, uint32_t mv) __attribute__((weak_import));
// r78: [0] ldob1 mV << 16 | vote result, [1] its SPMI read (enable << 16 | setpoint, or a negative error), [2]/[3] ldob16 the same,
// [4]/[6] the raw vote results.
int32_t gRails[8];
extern "C" {extern volatile int32_t native_ssc_stats[8]; int sheng_qrtr_ssc_send(const uint8_t *, uint32_t); uint32_t sheng_qrtr_ssc_pop(uint8_t *, uint32_t); void sheng_qrtr_ssc_ring(uint8_t *);}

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
volatile int32_t gRetval;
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
            gRetval = retval;
            gAnswered = 1;
            thread_wakeup((event_t)&gAnswered);   // r76: the waiting invoke wakes at once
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

// rot2: the UFS log no longer carries board rows on these boots, so the stats and the text also go to IODeviceTree:/chosen as
// x910-fastrpc-stats (16 x int32) and x910-fastrpc-text, read by the helper's ioprop command. Called from the thread only.
void publish() {
    static IORegistryEntry *chosen;   // no guard variables in the kernel: filled on the first call (one thread only)
    if (!chosen) chosen = IORegistryEntry::fromPath("/chosen", IORegistryEntry::getPlane("IODeviceTree"));
    if (!chosen) return;
    int32_t snap[16];
    for (unsigned i = 0; i < 16; ++i) snap[i] = x910_fastrpc_stats[i];
    if (OSData *d = OSData::withBytes(snap, sizeof snap)) {chosen->setProperty("x910-fastrpc-stats", d); d->release();}
    char text[sizeof x910_fastrpc_text];
    memcpy(text, x910_fastrpc_text, sizeof text); text[sizeof text - 1] = 0;
    if (OSData *t = OSData::withBytes(text, sizeof text)) {chosen->setProperty("x910-fastrpc-text", t); t->release();}
    // rot3: the IPC router's counters and announced services (ShengQrtr.c): does the sensors' QMI service 0x190 come up?
    int32_t q[16];
    for (unsigned i = 0; i < 16; ++i) q[i] = native_qrtr_stats[i];
    if (OSData *d = OSData::withBytes(q, sizeof q)) {chosen->setProperty("x910-qrtr-stats", d); d->release();}
    char qt[sizeof native_qrtr_text];
    memcpy(qt, (const void *)native_qrtr_text, sizeof qt); qt[sizeof qt - 1] = 0;
    if (OSData *t = OSData::withBytes(qt, sizeof qt)) {chosen->setProperty("x910-qrtr-text", t); t->release();}
    if (OSData *d = OSData::withBytes(gRails, sizeof gRails)) {chosen->setProperty("x910-sensor-rails", d); d->release();}
    int32_t sc[8];   // r72: the SSC client port's counters (ShengQrtr.c)
    for (unsigned i = 0; i < 8; ++i) sc[i] = native_ssc_stats[i];
    if (OSData *d = OSData::withBytes(sc, sizeof sc)) {chosen->setProperty("x910-ssc-stats", d); d->release();}
    char sl[sizeof native_servloc_text];   // r73: the locator's requests (ShengQrtr.c)
    memcpy(sl, (const void *)native_servloc_text, sizeof sl); sl[sizeof sl - 1] = 0;
    if (OSData *t = OSData::withBytes(sl, sizeof sl)) {chosen->setProperty("x910-servloc-text", t); t->release();}
}

// r78: the sensors' rails, PM8550B ldob1 and ldob16 (the Linux port keeps both always on: "sensors PD watchdog" otherwise; the sensors PD
// died with "SNS_SEE_I_0 exceeded processing time" right after loading its registry in rot10b/rot11). Constraints read in TWRP
// (/sys/class/regulator, Samsung's own device tree, rpmh-regulator-ldob1/-ldob16 on apps_rsc drv 2): ldob1 1.8 V fixed, ldob16
// 1.8-3.0 V (the Linux port: 3.0 V). Voted on through RPMh by command-db name at 1800 and 3000 mV; the SPMI reads (r77: PM8550B is not at
// SID 7 page 0x40 there) are kept for the record only.
void sensorRails() {
    if (!x910_rpmh_ldo_on) {gRails[0] = -9; return;}
    static const struct {const char *name; uint8_t page; uint16_t mv;} rails[2] = {{"ldob1", 0x40, 1800}, {"ldob16", 0x4f, 3000}};
    for (unsigned i = 0; i < 2; ++i) {
        uint8_t en = 0, lo = 0, hi = 0;
        int rc = x910_pmic_read8 ? x910_pmic_read8(7, rails[i].page, 0x46, &en) : -9;
        if (!rc) rc = x910_pmic_read8(7, rails[i].page, 0x40, &lo);
        if (!rc) rc = x910_pmic_read8(7, rails[i].page, 0x41, &hi);
        const int vote = x910_rpmh_ldo_on(rails[i].name, rails[i].mv);
        gRails[2 * i] = int32_t(rails[i].mv) << 16 | (vote & 0xff);           // mV voted << 16 | vote result (0 ok, negative failed)
        gRails[2 * i + 1] = rc ? rc : int32_t(uint32_t(en) << 16 | uint32_t(hi) << 8 | lo);
        gRails[4 + 2 * i] = vote;
    }
    IOSleep(20);   // the LDOs settle before the sensors domain starts
}

// Polled: the callbacks only set flags (a 50 ms step is far below what the DSP takes).
bool waitFor(volatile int &flag, unsigned ms) {
    for (unsigned waited = 0; !flag && waited < ms; waited += 50) IOSleep(50);
    return flag != 0;
}

// rot4: kern.x910_fastrpc, the FastRPC invoke of Linux's FASTRPC_IOCTL_INVOKE for a user-space listener (hexagonrpcd's protocol): root
// writes {'FRPC', handle, sc, nbufs, len[nbufs]} and the in-buffers' bytes, reads back {retval, status} and the out-buffers' bytes. The
// buffers are laid out as fastrpc_get_args does (remote args, invoke bufs, physical pages, fd and crc lists, then each buffer at a 128-byte
// boundary) in the attach's low DMA block, and the message carries the sensors domain's tgid and pd. One invoke at a time; 600 s at most (hexagonrpcd's next2 blocks until the DSP asks).
IOLock *gInvokeLock;
volatile uint32_t *gLow;
uint64_t gLowPa;
volatile int gReady;
uint32_t gSeq;
constexpr uint32_t kTgid = 4910, kMaxBufs = 16;
// Device memory: aligned 32-bit accesses only.
void devWrite(uint32_t off, const uint8_t *src, uint32_t len) {
    for (uint32_t i = 0; i < len; i += 4) {
        uint32_t w = 0;
        for (uint32_t k = 0; k < 4 && i + k < len; ++k) w |= uint32_t(src[i + k]) << (8 * k);
        gLow[(off + i) / 4] = w;
    }
}
void devRead(uint32_t off, uint8_t *dst, uint32_t len) {
    for (uint32_t i = 0; i < len; i += 4) {
        const uint32_t w = gLow[(off + i) / 4];
        for (uint32_t k = 0; k < 4 && i + k < len; ++k) dst[i + k] = uint8_t(w >> (8 * k));
    }
}
int invokeSysctl(struct sysctl_oid *, void *, int, struct sysctl_req *req) {
    if (!kauth_cred_issuser(kauth_cred_get())) return EPERM;
    if (!req->newptr) {   // read: the state
        int32_t st[4] = {gReady, x910_fastrpc_stats[0], int32_t(gSeq), 0};
        return SYSCTL_OUT(req, st, sizeof st);
    }
    if (!gReady || !gLow || !gInvokeLock) return EAGAIN;
    const size_t inLen = req->newlen;
    if (inLen < 16 || inLen > 0xe000) return EINVAL;
    uint8_t *in = static_cast<uint8_t *>(IOMallocData(inLen));
    if (!in) return ENOMEM;
    int err = SYSCTL_IN(req, in, inLen);
    uint32_t hdr[4 + kMaxBufs] = {};
    memcpy(hdr, in, 16);
    const uint32_t handle = hdr[1], sc = hdr[2], nbufs = hdr[3];
    const uint32_t nin = (sc >> 16) & 0xff, nout = (sc >> 8) & 0xff;
    if (!err && (hdr[0] != 0x43505246u || nbufs != nin + nout || nbufs > kMaxBufs || inLen < 16 + 4 * nbufs)) err = EINVAL;
    uint32_t len[kMaxBufs] = {}, at[kMaxBufs] = {}, inData = 0, outData = 0;
    if (!err) {
        memcpy(len, in + 16, 4 * nbufs);
        for (uint32_t i = 0; i < nbufs; ++i) (i < nin ? inData : outData) += len[i];
        if (16 + 4 * nbufs + inData != inLen) err = EINVAL;
    }
    // Layout: meta, then each buffer at the next 128-byte boundary.
    const uint32_t meta = (16 + 8 + 16) * nbufs + 8 * 16 + 4 * 64;
    uint32_t cursor = (meta + 127) & ~127u;
    for (uint32_t i = 0; !err && i < nbufs; ++i) {
        at[i] = cursor; cursor = (cursor + len[i] + 127) & ~127u;
        if (cursor > 0xe000) err = E2BIG;
    }
    uint8_t *out = nullptr;
    if (!err) out = static_cast<uint8_t *>(IOMallocData(8 + outData));
    if (!err && !out) err = ENOMEM;
    if (!err) {
        IOLockLock(gInvokeLock);
        for (uint32_t i = 0; i < meta / 4 + 1; ++i) gLow[i] = 0;
        const uint64_t va = uint64_t(uintptr_t(gLow));
        const uint32_t list = 16 * nbufs, pages = list + 8 * nbufs;
        const uint8_t *src = in + 16 + 4 * nbufs;
        for (uint32_t i = 0; i < nbufs; ++i) {
            const uint64_t pv = va + at[i];
            gLow[(16 * i) / 4] = uint32_t(pv); gLow[(16 * i) / 4 + 1] = uint32_t(pv >> 32);
            gLow[(16 * i) / 4 + 2] = len[i]; gLow[(16 * i) / 4 + 3] = 0;
            gLow[(list + 8 * i) / 4] = len[i] ? 1 : 0; gLow[(list + 8 * i) / 4 + 1] = i;
            if (len[i]) {
                const uint64_t first = (gLowPa + at[i]) & ~0xfffull, last = (gLowPa + at[i] + len[i] - 1) & ~0xfffull;
                const uint64_t page = first | kSession << 32;
                gLow[(pages + 16 * i) / 4] = uint32_t(page); gLow[(pages + 16 * i) / 4 + 1] = uint32_t(page >> 32);
                gLow[(pages + 16 * i) / 4 + 2] = uint32_t(last - first + 0x1000); gLow[(pages + 16 * i) / 4 + 3] = 0;
            }
            if (i < nin && len[i]) {devWrite(at[i], src, len[i]); src += len[i];}
        }
        __builtin_arm_dsb(0xf);
        FastRpcMsg msg = {};
        msg.pid = int32_t(kTgid);
        msg.tid = 2;
        gSeq = (gSeq % 250) + 2;                       // context ids 2..251 (1 was the attach)
        msg.ctx = (uint64_t(gSeq) << 4) | kSensorsPd;
        msg.handle = handle;
        msg.sc = sc;
        msg.addr = gLowPa | kSession << 32;
        msg.size = (cursor + 0xfff) & ~0xfffu;
        gAnswered = 0; gRetval = -1; gSentCtx = msg.ctx;
        int32_t status = 0;
        if (!sheng_adsp_send || sheng_adsp_send(gChannel, &msg, sizeof msg)) status = -1;
        else {
            // r76: woken by onReceive (IOSleep(1) polling cost far more than 1 ms a call here: the sensors' threads overran their
            // processing time while the registry loaded); at most 600 s (the listener's next2 waits for the DSP's next request).
            uint64_t start = 0, now = 0, deadline = 0;
            clock_get_uptime(&start);
            clock_interval_to_deadline(600, kSecondScale, &deadline);
            while (!gAnswered) {
                assert_wait_timeout((event_t)&gAnswered, THREAD_UNINT, 100, kMillisecondScale);
                if (gAnswered) {clear_wait(current_thread(), THREAD_AWAKENED); break;}
                thread_block(THREAD_CONTINUE_NULL);
                clock_get_uptime(&now);
                if (now > deadline) break;
            }
            if (!gAnswered) status = -2;
            clock_get_uptime(&now);
            uint64_t us = 0;
            absolutetime_to_nanoseconds(now - start, &us);
            us /= 1000;
            x910_fastrpc_stats[14] = int32_t(us > 0x7fffffff ? 0x7fffffff : us);   // r76: the last invoke's wait (us)
            x910_fastrpc_stats[15] = x910_fastrpc_stats[15] + 1;                    // invokes answered or timed out
        }
        __builtin_arm_dsb(0xf);
        const int32_t rv = gRetval;
        memcpy(out, &rv, 4); memcpy(out + 4, &status, 4);
        uint8_t *dst = out + 8;
        for (uint32_t i = nin; i < nbufs; ++i) if (len[i]) {devRead(at[i], dst, len[i]); dst += len[i];}
        IOLockUnlock(gInvokeLock);
        err = SYSCTL_OUT(req, out, 8 + outData);
    }
    if (out) IOFreeData(out, 8 + outData);
    IOFreeData(in, inLen);
    return err;
}
// r72: kern.x910_ssc for root: a write sends one whole QMI message (header + TLVs) to the sensors' service 0x190 from our client port and
// reads back {int32 rc}; a read without new data pops the oldest message the service sent us: {uint32 length} + its bytes (length 0: none).
IOLock *gSscLock;
int sscSysctl(struct sysctl_oid *, void *, int, struct sysctl_req *req) {
    if (!kauth_cred_issuser(kauth_cred_get())) return EPERM;
    IOLock *lock = gSscLock;   // made with the invoke lock once the domain is attached
    if (!lock) return EAGAIN;
    if (req->newptr) {
        const size_t n = req->newlen;
        if (n < 7 || n > 4096) return EINVAL;
        uint8_t *in = static_cast<uint8_t *>(IOMallocData(n));
        if (!in) return ENOMEM;
        int err = SYSCTL_IN(req, in, n);
        int32_t rc = -3;
        if (!err) {IOLockLock(lock); rc = sheng_qrtr_ssc_send(in, uint32_t(n)); IOLockUnlock(lock);}
        IOFreeData(in, n);
        return err ? err : SYSCTL_OUT(req, &rc, sizeof rc);
    }
    uint8_t *out = static_cast<uint8_t *>(IOMallocData(4 + 2048));
    if (!out) return ENOMEM;
    IOLockLock(lock);
    const uint32_t got = sheng_qrtr_ssc_pop(out + 4, 2048);
    IOLockUnlock(lock);
    memcpy(out, &got, 4);
    const int err = SYSCTL_OUT(req, out, 4 + got);
    IOFreeData(out, 4 + 2048);
    return err;
}
struct sysctl_oid gSscOid = {&sysctl__kern_children, {nullptr}, OID_AUTO, static_cast<int>(CTLTYPE_OPAQUE | CTLFLAG_RW | CTLFLAG_LOCKED | CTLFLAG_OID2),
    nullptr, 0, "x910_ssc", sscSysctl, "S", "X910 QMI messages to/from the sensors service 0x190", SYSCTL_OID_VERSION, 0};

struct sysctl_oid gInvokeOid = {&sysctl__kern_children, {nullptr}, OID_AUTO, static_cast<int>(CTLTYPE_OPAQUE | CTLFLAG_RW | CTLFLAG_LOCKED | CTLFLAG_OID2),
    nullptr, 0, "x910_fastrpc", invokeSysctl, "S", "X910 FastRPC invoke to the sensors domain", SYSCTL_OID_VERSION, 0};

void fastRpcThread(void *parameter, wait_result_t) {
    const unsigned level = unsigned(uintptr_t(parameter));
    static const ShengAdspClient client = {onState, onReceive};
    gChannel = sheng_adsp_channel("fastrpcglink-apps-dsp", 512, 8, 0, &client, nullptr);
    if (!gChannel) {x910_fastrpc_stats[0] = -1; publish(); return;}
    x910_fastrpc_stats[0] = 1;
    publish();
    if (level < 2) {publish(); return;}
    // The DSP starts 90 s or more after boot (x910-adsp-delay) and opens its channels once its root domain runs.
    if (!waitFor(gUp, 600000)) {x910_fastrpc_stats[0] = -2; publish(); return;}
    publish();
    IOSleep(5000);   // let the DSP's other domains (audio, the service locator) settle first
    sensorRails();   // r77
    publish();
    Region smmu = {};
    if (!mapRegion(kSmmu, TB_APPS_SMMU_SIZE, smmu)) {x910_fastrpc_stats[0] = -3; publish(); return;}
    const uint64_t pa = lowBlock();
    if (!pa || (pa & 0xfff) || pa + kLowBytes > 0x100000000ULL) {x910_fastrpc_stats[0] = -4; publish(); return;}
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
        if (!(result & 1)) {x910_fastrpc_stats[0] = -5; publish(); return;}
    }
    x910_fastrpc_stats[0] = 3;
    Region low = {};
    if (!mapRegion(pa, kLowBytes, low)) {x910_fastrpc_stats[0] = -6; publish(); return;}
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
    if (!sheng_adsp_send || sheng_adsp_send(gChannel, &msg, sizeof msg)) {x910_fastrpc_stats[9] = x910_fastrpc_stats[9] + 1; x910_fastrpc_stats[0] = -7; publish(); return;}
    x910_fastrpc_stats[0] = 5;
    publish();
    if (!waitFor(gAnswered, 20000)) {publish(); return;}   // stage stays 5: no answer
    clock_get_uptime(&t1);
    uint64_t ns = 0;
    absolutetime_to_nanoseconds(t1 - t0, &ns);
    x910_fastrpc_stats[7] = int32_t(ns / 1000000);
    x910_fastrpc_stats[0] = 6;
    gLow = w; gLowPa = pa;
    if (!gInvokeLock) gInvokeLock = IOLockAlloc();
    gReady = gInvokeLock != nullptr;
    sysctl_register_oid(&gInvokeOid);
    if (!gSscLock) gSscLock = IOLockAlloc();
    if (uint8_t *ring = static_cast<uint8_t *>(IOMallocData(16 * 2048))) sheng_qrtr_ssc_ring(ring);   // never freed: the port lives for good
    sysctl_register_oid(&gSscOid);
    publish();
    for (unsigned k = 0; k < 600; ++k) {IOSleep(1000); publish();}   // the domain's own later messages keep showing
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
