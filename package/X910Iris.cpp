// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 iris1 (2026-11-11): the video core of the SM8550 (Iris, VPU3, HFI generation 2; video-codec@aa00000), stage 1 of hardware video
// decode: power, firmware, the host/firmware queues and the firmware's version. Facts and their sources: ~/x910-work/iris-ref
// (BRINGUP-SPEC.md, taken from Linux drivers/media/platform/qcom/iris, videocc-sm8550.c, gcc-sm8550.c, clk-alpha-pll.c, gdsc.c).
//
// Boot argument x910-iris: 1 = power only (GCC and videocc clocks, PLL0 at 720 MHz, both power switches) and a register survey;
// 2 = also the firmware (PAS id 9 into the carveout 0x9bb00000 + 0x700000, the content-protection ranges) and its boot;
// 3 = also the HFI system init, the image version and the inter-frame power collapse property; 4 = also the decode service (stage 2,
// iris2: IOService X910VideoDecoder with a user client, one H.264 decode session per client; see "stage 2" below). The DMA window
// (streams 0x1940 and 0x1947 on a translated context bank, x910-iris-mb MiB at device address 0x30000000) is made by NativeUfs.cpp.
// x910-iris-delay (seconds, default 135): the thread waits for the Data volume (the firmware file) and stays clear of the audio DSP's
// own PAS calls (90 s + 20 s). x910-iris-fw: the firmware file (default: the first of vpu30_4v.mbn, vpu30_p4.mbn, vpu.mbn in
// /private/var/ngpu/fw that opens).
//
// One thread does everything and polls: no interrupt is attached in this stage (the core's line, SPI 174, stays disabled at the GIC).
// Results: IODeviceTree:/chosen x910-iris (24 ints), x910-iris-text (the firmware's version) and x910-iris-dbg (its last debug lines).
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IORegistryEntry.h>
#include <IOKit/IODeviceTreeSupport.h>
#include <IOKit/IOService.h>
#include <IOKit/IOPlatformExpert.h>
#include <IOKit/IOUserClient.h>
#include <IOKit/IOSubMemoryDescriptor.h>
#include <IOKit/IOLocks.h>
#include <libkern/c++/OSMetaClass.h>
#include <libkern/c++/OSData.h>
#include <kern/thread.h>
#include <sys/errno.h>
#include <pexpert/pexpert.h>
extern "C" {
#include "QcomMdt.h"
#include "QcomScm.h"
#include "QcomRpmh.h"
int sheng_fw_open(const char *path, void **handle, uint64_t *size);
int sheng_fw_read(void *handle, uint64_t offset, void *to, size_t length);
void sheng_fw_close(void *handle);
boolean_t pmap_valid_page(ppnum_t pn);
extern uint8_t *native_ufs_iris_va;
extern volatile uint32_t native_ufs_iris_iova, native_ufs_iris_bytes, native_ufs_iris_stream[4];
extern volatile uintptr_t native_ufs_iris_cb;
extern uint8_t *native_ufs_iris_cva;
extern IOBufferMemoryDescriptor *native_ufs_iris_md;
extern volatile uint32_t native_ufs_iris_md_offset;
int armcpu_spi_attach(uint32_t, bool, void (*)(void *), void *, uint32_t *, uint64_t *) __attribute__((weak_import));
extern kmod_info_t g_kernel_kmod_info;
void x910_iris_static_init(void) __asm__("__GLOBAL__sub_I_X910Iris.cpp");
// Stage 2 counters: [0] service state (1 registered, negative failed), [1] interrupts, [2] sessions opened, [3] closed, [4] access units
// queued, [5] pictures delivered, [6] settings changes, [7] session errors (last type in [8]), [9] bytes of the window in use,
// [10] queue-full or allocation failures, [11] pictures dropped, [12] interrupt attach error, [13] rail votes (negative: failed step;
// else mmcx index | mxc index << 8 | 1 << 16 with the bus vote | TCS status << 20), [14] the read-only dividers (0x80c4 | 0x8070 << 8)
// and the generator's divider field << 16.
volatile uint32_t x910_iris_dec[16];
// [0] stage (see Stage; negative: the step that failed), [1] its error, [2] GCC video AHB CBCR, [3] GCC video AXI0 CBCR, [4] PLL0 mode,
// [5] PLL0 L, [6] RCG config, [7] MVS0C GDSCR, [8] MVS0 GDSCR, [9] MVS0C CBCR, [10] MVS0 CBCR, [11] firmware KiB, [12] last SCM x0,
// [13] its x1, [14] CTRL_STATUS, [15] boot polls, [16] message entries read, [17] debug entries read, [18] flags of the firmware's answer
// to INIT (-1: none), [19] type of the last system error packet, [20] WRAPPER_INTR_STATUS bits seen, [21] stream word 0, [22] stream
// word 1, [23] ms from the first PAS call to "init done".
volatile int32_t x910_iris_stats[24];
char x910_iris_text[136], x910_iris_dbg[256];
char x910_iris_vt[768];   // the last lines the VideoToolbox plug-in sent (selector 7), newest last, '|' between them
}

namespace {
enum Stage {
    StMapped = 1, StClocks = 2, StPll = 3, StController = 4, StCore = 5, StFirmware = 6, StHeader = 7, StLoaded = 8, StReset = 9,
    StProtect = 10, StQueues = 11, StBooted = 12, StHwMode = 13, StInitSent = 14, StInitDone = 15, StVersion = 16,
};
constexpr uint64_t kIris = 0x0aa00000, kIrisSize = 0xf0000, kVideoCc = 0x0aaf0000, kVideoCcSize = 0x10000, kGccVideo = 0x100000 + 0x32000;
constexpr uint64_t kFwBase = 0x9bb00000, kFwSize = 0x700000;
constexpr uint32_t kPas = 9;
// gcc-sm8550.c (offsets inside the 0x32000 page): GCC_VIDEO_AHB_CLK 0x32004 and GCC_VIDEO_XO_CLK 0x32030 (kept on by the GCC probe),
// gcc_video_axi0_clk 0x32018 (BRANCH_HALT_SKIP; bit 2 = GCC_VIDEO_AXI0_CLK_ARES, 1000 us).
constexpr uint32_t kGccAhb = 0x004, kGccAxi0 = 0x018, kGccXo = 0x030;
// videocc-sm8550.c.
constexpr uint32_t kPll0 = 0x0, kRcg = 0x8000, kGdscMvs0c = 0x804c, kGdscMvs0 = 0x80a4, kCbcrMvs0c = 0x8064, kCbcrMvs0 = 0x80b8;
constexpr uint32_t kCcAhb = 0x80f4, kCcXo = 0x8124, kCcSleep = 0x8140;
constexpr uint32_t kPllMode = 0x0, kPllOpmode = 0x4, kPllUserCtl = 0x18, kPllLock = 1u << 31, kPllOutCtrl = 1u << 0, kPllResetN = 1u << 2;
// iris_vpu_register_defines.h / iris_vpu_common.c.
constexpr uint32_t kA2hClear = 0xA001C, kCtrlInit = 0xA0048, kCtrlStatus = 0xA004C, kQtblInfo = 0xA0050, kQtblAddr = 0xA0054;
constexpr uint32_t kSciaArg3 = 0xA0058, kSfrAddr = 0xA005C, kUcAddr = 0xA0064, kUcSize = 0xA0068, kH2xEnable = 0xA0148;
constexpr uint32_t kSoftInt = 0xA0150, kBridgeReset = 0xA0160, kX2Rpmh = 0xA0168, kIntrStatus = 0xB000C, kIntrMask = 0xB0010;
constexpr uint32_t kCoreClockConfig = 0xB0088;
// iris_hfi_queue.h.
constexpr uint32_t kQueueBytes = 0x100000, kTableHeader = 456, kQueueHeader = 56, kSfrOffset = 0x301000, kSfrBytes = 0x1000, kUcBytes = 0x400000;
// iris_hfi_gen2_defines.h / iris_hfi_gen2_packet.h.
constexpr uint32_t kCmdInit = 0x01000001, kPropImageVersion = 0x03000001, kPropIfpc = 0x03000002;
constexpr uint32_t kHostIntr = 1, kHostResponse = 2, kHostNonDiscardable = 4, kHostGet = 8, kPayloadNone = 0, kPayloadU32 = 1;
constexpr uint32_t kFwSuccess = 1, kFwSystemError = 8;

struct Window {IOMemoryMap *map; volatile uint8_t *va;};
bool mapWindow(Window &w, uint64_t base, uint64_t size, IOOptionBits cache = kIOMapInhibitCache) {
    IODeviceMemory *memory = IODeviceMemory::withRange(base, size);
    w.map = memory ? memory->map(kIOMapAnywhere | cache) : nullptr;
    if (memory) memory->release();
    w.va = w.map ? reinterpret_cast<volatile uint8_t *>(w.map->getVirtualAddress()) : nullptr;
    return w.va != nullptr;
}
uint32_t rd(const Window &w, uint64_t at) {return *reinterpret_cast<volatile uint32_t *>(w.va + at);}
void wr(const Window &w, uint64_t at, uint32_t value) {*reinterpret_cast<volatile uint32_t *>(w.va + at) = value; __asm__ volatile("dsb sy" ::: "memory");}
Window gIris, gCc, gGcc, gFw;
uint32_t gLevel;

void publish() {
    static IORegistryEntry *chosen;   // one thread only
    if (!chosen) chosen = IORegistryEntry::fromPath("/chosen", gIODTPlane);
    if (!chosen) return;
    int32_t snap[24];
    for (unsigned i = 0; i < 24; ++i) snap[i] = x910_iris_stats[i];
    if (OSData *d = OSData::withBytes(snap, sizeof snap)) {chosen->setProperty("x910-iris", d); d->release();}
    if (OSData *t = OSData::withBytes(x910_iris_text, sizeof x910_iris_text)) {chosen->setProperty("x910-iris-text", t); t->release();}
    if (OSData *t = OSData::withBytes(x910_iris_dbg, sizeof x910_iris_dbg)) {chosen->setProperty("x910-iris-dbg", t); t->release();}
    uint32_t dec[16];
    for (unsigned i = 0; i < 16; ++i) dec[i] = x910_iris_dec[i];
    if (OSData *d = OSData::withBytes(dec, sizeof dec)) {chosen->setProperty("x910-iris-dec", d); d->release();}
    if (OSData *t = OSData::withBytes(x910_iris_vt, sizeof x910_iris_vt)) {chosen->setProperty("x910-iris-vt", t); t->release();}
}
void stage(int value) {x910_iris_stats[0] = value; printf("x910-iris: stage %d\n", value); publish();}
bool fail(int step, int error) {
    x910_iris_stats[1] = error; x910_iris_stats[0] = -step;
    printf("x910-iris: step %d failed (%d)\n", step, error);
    publish();
    return false;
}
void survey() {
    x910_iris_stats[2] = (int32_t)rd(gGcc, kGccAhb); x910_iris_stats[3] = (int32_t)rd(gGcc, kGccAxi0);
    x910_iris_stats[4] = (int32_t)rd(gCc, kPll0 + kPllMode); x910_iris_stats[5] = (int32_t)rd(gCc, kPll0 + 0x10);
    x910_iris_stats[6] = (int32_t)rd(gCc, kRcg + 4); x910_iris_stats[7] = (int32_t)rd(gCc, kGdscMvs0c);
    x910_iris_stats[8] = (int32_t)rd(gCc, kGdscMvs0); x910_iris_stats[9] = (int32_t)rd(gCc, kCbcrMvs0c);
    x910_iris_stats[10] = (int32_t)rd(gCc, kCbcrMvs0);
}
template <typename Condition> bool pollUs(unsigned limit, unsigned step, Condition condition) {
    for (unsigned waited = 0;; waited += step) {
        if (condition()) return true;
        if (waited >= limit) return false;
        IODelay(step);
    }
}

// ---- clocks and power (videocc-sm8550.c, gdsc.c, clk-alpha-pll.c lucid evo/ole) ----
void branchOn(const Window &w, uint32_t at) {const uint32_t v = rd(w, at); if (!(v & 1)) wr(w, at, v | 1);}
// gdsc_init's wait fields (EN_REST 2, EN_FEW 2, CLK_DIS 6; hardware control and the software override off), gdsc_toggle_logic with
// POLL_CFG_GDSCR (power-up complete = CFG_GDSCR bit 16), then RETAIN_FF_ENABLE.
bool gdscOn(uint32_t gdscr) {
    uint32_t v = rd(gCc, gdscr);
    v = (v & ~((0xfffu << 12) | (1u << 1) | (1u << 2))) | (2u << 20) | (2u << 16) | (6u << 12);
    wr(gCc, gdscr, v);
    wr(gCc, gdscr, v & ~1u);
    if (!pollUs(4000, 50, [gdscr] {return (rd(gCc, gdscr + 4) & (1u << 16)) != 0;}) && !(rd(gCc, gdscr) & (1u << 31))) return false;
    wr(gCc, gdscr, rd(gCc, gdscr) | (1u << 11));
    IODelay(10);
    return true;
}
bool pllOn() {
    const uint32_t mode = rd(gCc, kPll0 + kPllMode), opmode = rd(gCc, kPll0 + kPllOpmode);
    if ((opmode & 1) && (mode & kPllOutCtrl) && (mode & kPllLock)) return true;   // running already: left alone
    // video_cc_pll0_config: L 0x25, alpha 0x8000 (720 MHz from 19.2 MHz); clk_lucid_ole_pll_configure puts the calibration L values
    // (0x44) in the upper half of the L register; zero values are skipped.
    static const uint32_t off[] = {0x10, 0x14, 0x20, 0x24, 0x28, 0x1c, 0x30, 0x34, 0x38};
    static const uint32_t val[] = {0x25u | 0x44u << 16 | 0x44u << 24, 0x8000, 0x20485699u, 0x00182261u, 0x82aa299cu, 5, 3, 0x9000, 0x34};
    for (unsigned i = 0; i < sizeof off / sizeof off[0]; ++i) wr(gCc, kPll0 + off[i], val[i]);
    wr(gCc, kPll0 + kPllMode, rd(gCc, kPll0 + kPllMode) & ~kPllOutCtrl);
    wr(gCc, kPll0 + kPllOpmode, 0);                                               // standby
    wr(gCc, kPll0 + kPllMode, rd(gCc, kPll0 + kPllMode) | kPllResetN);
    wr(gCc, kPll0 + kPllOpmode, 1);                                               // run
    if (!pollUs(5000, 20, [] {return (rd(gCc, kPll0 + kPllMode) & kPllLock) != 0;})) return false;
    wr(gCc, kPll0 + kPllUserCtl, rd(gCc, kPll0 + kPllUserCtl) | 7);
    wr(gCc, kPll0 + kPllMode, rd(gCc, kPll0 + kPllMode) | kPllOutCtrl);
    return true;
}
// video_cc_mvs0_clk_src: source 1 (PLL0 main), divider 1 (field 2 * 1 - 1), then the update bit.
// The root is forced on for the update (CMD bit 1; bit 31 = root off), as the GPU clock code does for its generators: no branch
// below it runs yet.
bool rcgSet() {
    wr(gCc, kRcg, rd(gCc, kRcg) | 2);
    pollUs(2000, 20, [] {return (rd(gCc, kRcg) & (1u << 31)) == 0;});
    wr(gCc, kRcg + 4, (rd(gCc, kRcg + 4) & ~(0x1fu | 7u << 8 | 3u << 12 | 1u << 20)) | 1u << 8 | 1u);
    wr(gCc, kRcg, rd(gCc, kRcg) | 1);
    const bool done = pollUs(5000, 20, [] {return (rd(gCc, kRcg) & 1) == 0;});
    wr(gCc, kRcg, rd(gCc, kRcg) & ~2u);
    return done;
}
// ---- rails and bus (iris3): what Linux asks through required-opps and the interconnect framework, as active RPMh requests ----
// iris2b/iris3a/iris3b: the whole system froze at the moment the codec hardware started on the first access unit. Nothing in this
// kernel had ever voted the multimedia rails or the multimedia bus: they sat where the boot loader's display left them. The video
// core's operating points need mxc and mmcx (240 MHz: svs / low_svs) and its memory path needs the multimedia NoC's SF side, which
// BCM MM1 enables (interconnect sm8550: MASTER_VIDEO -> qns_mem_noc_sf). x910-iris-rail=<level> (default 256 = nominal; 0: no vote)
// votes both rails at least at that level and MM1's enable bit, through active TCS 2 of the apps RSC (the WiFi and DDR requests use
// TCS 0, the audio DSP's TCS 1).
void railsVote() {
    unsigned level = 256;
    PE_parse_boot_argn("x910-iris-rail", &level, sizeof level);
    if (!level) return;
    constexpr uint64_t kRscDrv = 0x17a20000, kRscTcs = 0xd00, kCmdDb = 0x81c60000, kCmdDbSize = 0x20000;
    uint8_t *db = static_cast<uint8_t *>(IOMallocData(kCmdDbSize));
    Window dbw = {}, rsc = {};
    if (!db || !mapWindow(dbw, kCmdDb, kCmdDbSize)) {x910_iris_dec[13] = (uint32_t)-1; if (db) IOFreeData(db, kCmdDbSize); return;}
    for (uint64_t i = 0; i < kCmdDbSize; i += 4) {const uint32_t w = rd(dbw, i); memcpy(db + i, &w, 4);}
    dbw.map->release();
    QcomRpmhResource mmcx, mxc, mm1;
    uint32_t mmcxIndex = 0, mxcIndex = 0;
    const bool rails = !qcom_cmd_db_find(db, kCmdDbSize, "mmcx.lvl", &mmcx) && !qcom_cmd_db_find(db, kCmdDbSize, "mxc.lvl", &mxc) &&
                       !qcom_rpmh_level_index(&mmcx, level, &mmcxIndex) && !qcom_rpmh_level_index(&mxc, level, &mxcIndex);
    const bool bus = !qcom_cmd_db_find(db, kCmdDbSize, "MM1", &mm1);
    IOFreeData(db, kCmdDbSize);
    if (!rails) {x910_iris_dec[13] = (uint32_t)-2; return;}
    if (!mapWindow(rsc, kRscDrv, 0x10000)) {x910_iris_dec[13] = (uint32_t)-3; return;}
    const QcomRscLayout layout = qcom_rsc_layout(rd(rsc, 0));
    const unsigned tcs = 2;
    // BCM vote word: commit | valid | x << 14 | y; an enable-mask BCM takes its mask in y.
    const uint32_t addresses[3] = {mmcx.address, mxc.address, mm1.address}, values[3] = {mmcxIndex, mxcIndex, 1u << 30 | 1u << 29 | 1u};
    QcomRpmhWrite writes[16];
    const unsigned n = qcom_rpmh_active_request(&layout, tcs, addresses, values, bus ? 3 : 2, writes, 16);
    if (!n) {x910_iris_dec[13] = (uint32_t)-4; return;}
    for (unsigned i = 0; i < n; ++i) wr(rsc, kRscTcs + writes[i].offset, writes[i].value);
    IOSleep(20);   // the AOP's answer (the rails take a few ms to move)
    const uint32_t status = rd(rsc, kRscTcs + layout.status + tcs * layout.tcs_stride);
    const unsigned m = qcom_rpmh_finish(&layout, tcs, writes, 16);
    for (unsigned i = 0; i < m; ++i) wr(rsc, kRscTcs + writes[i].offset, writes[i].value);
    x910_iris_dec[13] = mmcxIndex | mxcIndex << 8 | (bus ? 1u << 16 : 0) | (status & 0xfff) << 20;
    printf("x910-iris: rails voted: mmcx %u mxc %u (level %u) bus %d tcs status %x\n", mmcxIndex, mxcIndex, level, bus, status);
    IOSleep(10);
}

bool powerOn() {
    railsVote();
    // The bus clocks of the clock controller itself, then its always-on branches.
    branchOn(gGcc, kGccAhb); branchOn(gGcc, kGccXo);
    IODelay(50);
    branchOn(gCc, kCcAhb); branchOn(gCc, kCcXo); branchOn(gCc, kCcSleep);
    survey();
    stage(StClocks);
    if (!pllOn()) {survey(); return fail(StPll, -60);}
    if (!rcgSet()) {survey(); return fail(StPll, -61);}
    // The two dividers below the generator are read-only for Linux (it trusts their reset values: /3 to the codec core, giving
    // 240 MHz from 720). A smaller one would clock the core far above its highest operating point (533 MHz): the generator's own
    // divider then makes up for it (field = 2 * divide - 1 with divide = 3 / the core's divider).
    {
        const uint32_t coreDiv = (rd(gCc, 0x80c4) & 0xf) + 1, ctlDiv = (rd(gCc, 0x8070) & 0xf) + 1;
        uint32_t field = 1;
        if (coreDiv < 3) {
            field = 6 / coreDiv - 1;
            wr(gCc, kRcg, rd(gCc, kRcg) | 2);
            wr(gCc, kRcg + 4, (rd(gCc, kRcg + 4) & ~0x1fu) | field);
            wr(gCc, kRcg, rd(gCc, kRcg) | 1);
            pollUs(5000, 20, [] {return (rd(gCc, kRcg) & 1) == 0;});
            wr(gCc, kRcg, rd(gCc, kRcg) & ~2u);
        }
        x910_iris_dec[14] = (coreDiv - 1) | (ctlDiv - 1) << 8 | field << 16;
        printf("x910-iris: dividers: core /%u controller /%u, generator field %u\n", coreDiv, ctlDiv, field);
    }
    survey();
    stage(StPll);
    // iris_vpu_power_on_controller: the controller's switch, a pulse of the bus reset, the bus clock, the controller clock.
    if (!gdscOn(kGdscMvs0c)) {survey(); return fail(StController, -60);}
    wr(gGcc, kGccAxi0, rd(gGcc, kGccAxi0) | (1u << 2));
    IODelay(1000);
    wr(gGcc, kGccAxi0, rd(gGcc, kGccAxi0) & ~(1u << 2));
    IODelay(1000);
    branchOn(gGcc, kGccAxi0);
    branchOn(gCc, kCbcrMvs0c);
    if (!pollUs(5000, 20, [] {return (rd(gCc, kCbcrMvs0c) & (1u << 31)) == 0;})) {survey(); return fail(StController, -61);}
    survey();
    stage(StController);
    // iris_vpu_power_on_hw: the codec core's switch (software mode) and its clock (BRANCH_HALT_SKIP: not polled).
    if (!gdscOn(kGdscMvs0)) {survey(); return fail(StCore, -60);}
    branchOn(gCc, kCbcrMvs0);
    IODelay(200);
    wr(gIris, kCoreClockConfig, 0);                      // iris_vpu_set_preset_registers
    wr(gIris, kIntrMask, rd(gIris, kIntrMask) & ~0xcu);   // iris_vpu_interrupt_init: the watchdog and message interrupts unmasked
    survey();
    x910_iris_stats[14] = (int32_t)rd(gIris, kCtrlStatus);
    stage(StCore);
    return true;
}

// ---- secure world calls ----
struct ScmResult {int64_t x0; uint64_t x1;};
ScmResult scm(uint32_t service, uint32_t command, uint32_t arginfo, uint64_t a, uint64_t b, uint64_t c, uint64_t d) {
    ScmResult result = {-1, 0};
    for (unsigned busy = 0; busy < 20; ++busy) {
        uint64_t function = qcom_scm_fn(service, command), session = 0;
        unsigned resumes = 0;
        for (;;) {
            register uint64_t x0 __asm__("x0") = function, x1 __asm__("x1") = arginfo, x2 __asm__("x2") = a, x3 __asm__("x3") = b,
                              x4 __asm__("x4") = c, x5 __asm__("x5") = d, x6 __asm__("x6") = session, x7 __asm__("x7") = 0;
            __asm__ volatile("smc #0" : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3), "+r"(x4), "+r"(x5), "+r"(x6), "+r"(x7)
                             :: "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "memory");
            result = {(int64_t)x0, x1};
            if ((int64_t)x0 != QCOM_SCM_INTERRUPTED || ++resumes > 100000) break;
            function = QCOM_SCM_INTERRUPTED;
            session = x6;
        }
        if (result.x0 != QCOM_SCM_V2_EBUSY) break;
        IOSleep(30);
    }
    x910_iris_stats[12] = (int32_t)result.x0;
    x910_iris_stats[13] = (int32_t)result.x1;
    return result;
}
bool scmOk(const ScmResult &r) {return r.x0 == 0 && r.x1 == 0;}

// ---- the firmware: read whole into kernel memory, metadata to the secure world, segments into the carveout in word stores ----
struct Blob {uint8_t *data; uint64_t size;};
Blob gBlob;
QcomMdtImage gMdt;
int blobRead(void *, uint64_t offset, void *to, size_t length) {
    if (!gBlob.data || offset > gBlob.size || length > gBlob.size - offset) return -1;
    memcpy(to, gBlob.data + offset, length);
    return 0;
}
int readFirmware() {
    char chosen[112] = "";
    const bool named = PE_parse_boot_argn("x910-iris-fw", chosen, sizeof chosen) && chosen[0];
    static const char *const names[] = {"/private/var/ngpu/fw/vpu30_4v.mbn", "/private/var/ngpu/fw/vpu30_p4.mbn", "/private/var/ngpu/fw/vpu.mbn"};
    static const uint32_t pauses[] = {2, 4, 8, 16, 30};
    void *file = nullptr;
    uint64_t size = 0;
    int rc = ENOENT;
    for (unsigned attempt = 0; !file; ++attempt) {
        if (named) rc = sheng_fw_open(chosen, &file, &size);
        else for (unsigned i = 0; i < 3 && !file; ++i) {rc = sheng_fw_open(names[i], &file, &size); if (rc) file = nullptr;}
        if (file || attempt == sizeof pauses / sizeof pauses[0]) break;
        IOSleep(pauses[attempt] * 1000);
    }
    if (!file) return rc ? rc : ENOENT;
    if (size < 4096 || size > (16u << 20)) {sheng_fw_close(file); return EFBIG;}
    gBlob.data = static_cast<uint8_t *>(IOMallocData((vm_size_t)size));
    if (!gBlob.data) {sheng_fw_close(file); return ENOMEM;}
    gBlob.size = size;
    for (uint64_t done = 0; done < size;) {
        const size_t n = size - done < (1u << 20) ? (size_t)(size - done) : (1u << 20);
        if (sheng_fw_read(file, done, gBlob.data + done, n)) {sheng_fw_close(file); return EIO;}
        done += n;
    }
    sheng_fw_close(file);
    x910_iris_stats[11] = (int32_t)(size >> 10);
    rc = qcom_mdt_parse(&gMdt, size, blobRead, nullptr);
    return rc ? 1000 - rc : 0;
}
void cleanToPoc(const void *start, size_t length) {
    uint64_t ctr;
    __asm__ volatile("mrs %0, ctr_el0" : "=r"(ctr));
    const uintptr_t line = static_cast<uintptr_t>(4) << ((ctr >> 16) & 15);
    for (uintptr_t a = reinterpret_cast<uintptr_t>(start) & ~(line - 1); a < reinterpret_cast<uintptr_t>(start) + length; a += line)
        __asm__ volatile("dc civac, %0" :: "r"(a) : "memory");
    __asm__ volatile("dsb sy" ::: "memory");
}
// Word stores only into the carveout (the audio DSP's load: the kernel's memcpy and bzero into such a region stalled the board).
void storeWords(volatile uint8_t *to, const uint8_t *from, uint64_t bytes) {
    volatile uint32_t *dst = reinterpret_cast<volatile uint32_t *>(to);
    uint64_t k = 0;
    for (; k + 4 <= bytes; k += 4) {
        uint32_t word = 0;
        if (from) memcpy(&word, from + k, 4);
        dst[k / 4] = word;
        if ((k & 0xffff) == 0xfffc) __asm__ volatile("dsb sy" ::: "memory");
    }
    for (; k < bytes; ++k) to[k] = from ? from[k] : 0;
    __asm__ volatile("dsb sy" ::: "memory");
}
bool loadFirmware() {
    // The carveout must not be memory the kernel manages (the loader's RAM window lies elsewhere; this is the check).
    for (uint64_t page = kFwBase >> 12; page < (kFwBase + kFwSize) >> 12; page += 0x100)
        if (pmap_valid_page((ppnum_t)page)) return fail(StFirmware, -14);
    int rc = readFirmware();
    if (rc) return fail(StFirmware, rc);
    if (qcom_mdt_span(&gMdt) > kFwSize) return fail(StFirmware, -27);
    // Mapped once, before any PAS call (as the audio DSP's carveouts), and cleared as Linux clears it.
    if (!mapWindow(gFw, kFwBase, kFwSize, kIOMapWriteCombineCache)) return fail(StFirmware, -12);
    printf("x910-iris: firmware %llu bytes, %u headers, span %llx, relocatable %u\n", (unsigned long long)gBlob.size, gMdt.count,
           (unsigned long long)qcom_mdt_span(&gMdt), gMdt.relocatable);
    storeWords(gFw.va, nullptr, kFwSize);
    stage(StFirmware);

    const uint64_t bytes = qcom_mdt_metadata_size(&gMdt);
    IOBufferMemoryDescriptor *meta = IOBufferMemoryDescriptor::inTaskWithPhysicalMask(
        kernel_task, (IOOptionBits)kIODirectionInOut | (IOOptionBits)kIOMemoryPhysicallyContiguous, bytes, 0xfffffffffffff000ull);
    if (!meta || meta->prepare() != kIOReturnSuccess) return fail(StHeader, -12);
    uint8_t *va = static_cast<uint8_t *>(meta->getBytesNoCopy());
    if (qcom_mdt_metadata(&gMdt, blobRead, nullptr, va, bytes)) return fail(StHeader, -5);
    cleanToPoc(va, bytes);
    const uint64_t phys = meta->getPhysicalSegment(0, nullptr, kIOMemoryMapperNone);
    if (!scmOk(scm(QCOM_SCM_SVC_PIL, QCOM_SCM_PAS_INIT_IMAGE, qcom_scm_args(2, QCOM_SCM_VAL, QCOM_SCM_RW, 0), kPas, phys, 0, 0))) return fail(StHeader, -1);
    if (gMdt.relocatable &&
        !scmOk(scm(QCOM_SCM_SVC_PIL, QCOM_SCM_PAS_MEM_SETUP, qcom_scm_args(3, 0, 0, 0), kPas, kFwBase, qcom_mdt_span(&gMdt), 0))) return fail(StHeader, -2);
    stage(StHeader);

    for (unsigned i = 0; i < gMdt.count; ++i) {
        const QcomMdtSegment &s = gMdt.segment[i];
        uint64_t at = 0;
        if (!s.load) continue;
        if (qcom_mdt_place(&gMdt, i, kFwBase, kFwSize, &at)) return fail(StLoaded, -7);
        if (s.file_offset > gBlob.size || s.file_size > gBlob.size - s.file_offset || s.file_size > s.memory_size) return fail(StLoaded, -8);
        printf("x910-iris: segment %u: %llu bytes at %llx\n", i, (unsigned long long)s.file_size, (unsigned long long)at);
        storeWords(gFw.va + at, gBlob.data + s.file_offset, s.file_size);   // the rest of the segment is zero already
    }
    stage(StLoaded);
    if (!scmOk(scm(QCOM_SCM_SVC_PIL, QCOM_SCM_PAS_AUTH_AND_RESET, qcom_scm_args(1, 0, 0, 0), kPas, 0, 0, 0))) return fail(StReset, -3);
    meta->complete();
    meta->release();
    stage(StReset);
    // tz_cp_config_vpu3 (qcom_scm_mem_protect_video_var): cp_start 0, cp_size 0x25800000, non-pixel start 0x01000000, size 0x24800000.
    if (!scmOk(scm(0x0c, 0x08, 4, 0, 0x25800000, 0x01000000, 0x24800000))) {
        scm(QCOM_SCM_SVC_PIL, QCOM_SCM_PAS_SHUTDOWN, qcom_scm_args(1, 0, 0, 0), kPas, 0, 0, 0);
        return fail(StProtect, -4);
    }
    stage(StProtect);
    return true;
}

// ---- the queues (iris_hfi_queue.c) ----
volatile uint8_t *gWin;      // the DMA window as the CPU sees it; the queue table sits at its start
uint32_t gIova;
volatile uint32_t *qh(unsigned queue) {return reinterpret_cast<volatile uint32_t *>(gWin + 288 + queue * kQueueHeader);}
volatile uint8_t *qd(unsigned queue) {return gWin + kTableHeader + queue * kQueueBytes;}
void barrier() {__asm__ volatile("dsb sy" ::: "memory");}
void queuesInit() {
    volatile uint32_t *t = reinterpret_cast<volatile uint32_t *>(gWin);
    for (unsigned i = 0; i < kTableHeader / 4; ++i) t[i] = 0;
    volatile uint32_t *sfr = reinterpret_cast<volatile uint32_t *>(gWin + kSfrOffset);
    for (unsigned i = 0; i < kSfrBytes / 4; ++i) sfr[i] = 0;
    t[1] = kTableHeader; t[2] = 288; t[3] = kQueueHeader; t[4] = 3; t[5] = 3;
    t[6] = 0x49524953; t[7] = 0x58393130;   // the host's cookie
    static const char name[] = "iris-hfi-queues";
    for (unsigned i = 0; i < sizeof name; ++i) gWin[32 + i] = (uint8_t)name[i];
    for (unsigned q = 0; q < 3; ++q) {
        volatile uint32_t *h = qh(q);
        h[0] = 1; h[1] = gIova + kTableHeader + q * kQueueBytes; h[2] = q | 0x0101u << 16; h[3] = kQueueBytes / 4;
        h[4] = 0; h[5] = 0; h[6] = 1; h[7] = 1; h[8] = q == 2 ? 0 : 1; h[9] = 0; h[10] = 0; h[11] = 0; h[12] = 0; h[13] = 0;
    }
    sfr[0] = kSfrBytes;
    barrier();
}
bool queueWrite(const uint32_t *packet, uint32_t bytes) {
    volatile uint32_t *h = qh(0);
    const uint32_t write = h[13] * 4, read = h[12] * 4;
    const uint32_t empty = write < read ? read - write : kQueueBytes - (write - read);
    if (write >= kQueueBytes || empty <= bytes) return false;
    h[9] = 0;
    for (uint32_t k = 0; k < bytes; k += 4) *reinterpret_cast<volatile uint32_t *>(qd(0) + (write + k) % kQueueBytes) = packet[k / 4];
    barrier();
    h[13] = ((write + bytes) % kQueueBytes) / 4;
    barrier();
    wr(gIris, kSoftInt, 1);   // iris_vpu_raise_interrupt
    return true;
}
// One entry of queue 1 (messages) or 2 (debug) into packet (4096 bytes): its size, 0 when the queue is empty, -1 on a bad entry.
int queueRead(unsigned queue, uint32_t *packet) {
    volatile uint32_t *h = qh(queue);
    const uint32_t write = h[13] * 4, read = h[12] * 4, request = queue == 1 ? 1 : 0;
    if (read == write) {h[8] = request; barrier(); return 0;}
    if (read >= kQueueBytes) return -1;
    const uint32_t bytes = *reinterpret_cast<volatile uint32_t *>(qd(queue) + read);
    if (!bytes) return -1;
    uint32_t next = write;
    int result = -1;
    if (bytes <= 4096) {
        for (uint32_t k = 0; k < bytes; k += 4) packet[k / 4] = *reinterpret_cast<volatile uint32_t *>(qd(queue) + (read + k) % kQueueBytes);
        next = (read + ((bytes + 3) & ~3u)) % kQueueBytes;
        result = (int)bytes;
    }
    h[8] = request;
    h[12] = next / 4;
    barrier();
    return result;
}

// ---- HFI generation 2 packets (iris_hfi_gen2_packet.c) ----
uint32_t gHeaderId, gPacketId;
struct Entry {uint32_t words[128]; uint32_t bytes;};
void entryBegin(Entry &e) {bzero(&e, sizeof e); e.bytes = 32; e.words[2] = gHeaderId++;}
void entryAdd(Entry &e, uint32_t type, uint32_t flags, uint32_t info, bool payload, uint32_t value) {
    uint32_t *p = e.words + e.bytes / 4;
    p[0] = 32 + (payload ? 4 : 0); p[1] = type; p[2] = flags; p[3] = info; p[4] = 0; p[5] = gPacketId++;
    if (payload) p[8] = value;
    e.bytes += p[0];
    e.words[0] = e.bytes;
    e.words[7] += 1;
}
bool gInitDone, gInitFailed, gVersion;
uint32_t gPacket[1024 + 1];
void appendDebug(const char *text, size_t length) {
    // The last lines, newest at the end.
    const size_t cap = sizeof x910_iris_dbg - 1;
    if (length > cap / 2) length = cap / 2;
    size_t have = strnlen(x910_iris_dbg, cap);
    if (have + length + 1 > cap) {
        const size_t drop = have + length + 1 - cap;
        memmove(x910_iris_dbg, x910_iris_dbg + drop, have - drop);
        have -= drop;
    }
    memcpy(x910_iris_dbg + have, text, length);
    x910_iris_dbg[have + length] = '|';
    x910_iris_dbg[have + length + 1] = 0;
}
void sessionEntry(const uint32_t *entry, uint32_t bytes);
void handleMessage(const uint32_t *entry, uint32_t bytes) {
    if (bytes < 64 || entry[0] != bytes) return;
    if (entry[1]) {sessionEntry(entry, bytes); return;}
    uint32_t at = 32;
    for (uint32_t i = 0; i < entry[7] && at + 32 <= bytes; ++i) {
        const uint32_t *p = entry + at / 4;
        const uint32_t size = p[0], type = p[1], flags = p[2];
        if (size < 32 || size > bytes - at) break;
        if ((flags & kFwSystemError) || (type > 0x05000000 && type < 0x06000000)) {
            x910_iris_stats[19] = (int32_t)type; gInitFailed = true;
            printf("x910-iris: system error packet type %x flags %x\n", type, flags);
        } else if (type == kCmdInit) {
            x910_iris_stats[18] = (int32_t)flags;
            if (flags & kFwSuccess) gInitDone = true; else gInitFailed = true;
        } else if (type == kPropImageVersion && size > 32) {
            const uint8_t *text = reinterpret_cast<const uint8_t *>(p + 8);
            size_t n = size - 32 < sizeof x910_iris_text - 1 ? size - 32 : sizeof x910_iris_text - 1;
            for (size_t k = 0; k < n; ++k) x910_iris_text[k] = text[k] ? (char)text[k] : ' ';
            while (n && x910_iris_text[n - 1] == ' ') --n;
            x910_iris_text[n] = 0;
            gVersion = true;
            printf("x910-iris: firmware version %s\n", x910_iris_text);
        }
        at += (size + 3) & ~3u;
    }
}
// iris_vpu_clear_interrupt and iris_hfi_gen2_response_handler, polled: true when something was read.
bool service() {
    const uint32_t status = rd(gIris, kIntrStatus);
    if (status & (0xcu | 0x40000000u)) {x910_iris_stats[20] |= (int32_t)status; wr(gIris, kA2hClear, 1);}
    bool any = false;
    for (unsigned n = 0; n < 64; ++n) {
        const int bytes = queueRead(1, gPacket);
        if (bytes <= 0) break;
        any = true;
        x910_iris_stats[16] = x910_iris_stats[16] + 1;
        handleMessage(gPacket, (uint32_t)bytes);
    }
    for (unsigned n = 0; n < 64; ++n) {
        const int bytes = queueRead(2, gPacket);
        if (bytes <= 0) break;
        any = true;
        x910_iris_stats[17] = x910_iris_stats[17] + 1;
        if (bytes > 17) {   // struct hfi_debug_header (16 bytes), the text from byte 17
            const char *text = reinterpret_cast<const char *>(gPacket) + 17;
            const size_t length = strnlen(text, (size_t)bytes - 17);
            appendDebug(text, length);
            reinterpret_cast<char *>(gPacket)[bytes] = 0;
            printf("x910-iris: fw: %s\n", text);
        }
    }
    return any;
}

bool boot() {
    gWin = native_ufs_iris_va;
    gIova = native_ufs_iris_iova;
    if (!gWin || !gIova || native_ufs_iris_bytes < kUcBytes) return fail(StQueues, -12);
    queuesInit();
    stage(StQueues);
    // iris_vpu_setup_ucregion_memory_map and iris_vpu_boot_firmware.
    wr(gIris, kUcAddr, gIova);
    wr(gIris, kUcSize, kUcBytes);
    wr(gIris, kQtblAddr, gIova);
    wr(gIris, kQtblInfo, 1);
    wr(gIris, kSfrAddr, gIova + kSfrOffset + 1);   // + core_arch (VIDEO_ARCH_LX)
    wr(gIris, kCtrlInit, 1);
    wr(gIris, kSciaArg3, 1);
    uint32_t status = 0, polls = 0;
    for (; polls < 2000; ++polls) {
        status = rd(gIris, kCtrlStatus);
        if (status) break;
        IODelay(100);
    }
    x910_iris_stats[14] = (int32_t)status; x910_iris_stats[15] = (int32_t)polls;
    if (!status) return fail(StBooted, -60);
    if ((status & 0xfe) == 0x4) return fail(StBooted, -22);   // "invalid setting for uc_region"
    wr(gIris, kH2xEnable, 1);
    wr(gIris, kX2Rpmh, 0);
    stage(StBooted);
    // iris_vpu_set_hwmode: the bridge reset sequence, then the codec core's switch under hardware control.
    // x910-iris-hwmode=0 leaves the switch in software mode (always on): a lever for the decode freeze of iris3.
    unsigned hwmode = 1;
    PE_parse_boot_argn("x910-iris-hwmode", &hwmode, sizeof hwmode);
    wr(gIris, kBridgeReset, 3); wr(gIris, kBridgeReset, 2); wr(gIris, kBridgeReset, 0);
    if (hwmode) wr(gCc, kGdscMvs0, rd(gCc, kGdscMvs0) | (1u << 1));
    IODelay(10);
    survey();
    stage(StHwMode);
    return true;
}
bool hfiInit() {
    Entry e;
    // sys init with the platform's UBWC properties (sm8550: macrotile, 32-byte minimum access, highest bank bit 16, swizzle levels 2
    // and 3, bank spreading).
    entryBegin(e);
    entryAdd(e, kCmdInit, kHostResponse | kHostIntr | kHostNonDiscardable, kPayloadU32, true, 1);
    static const uint32_t ubwc[7][2] = {{0x03000003, 8}, {0x03000004, 32}, {0x03000005, 16}, {0x03000006, 0}, {0x03000007, 1}, {0x03000008, 1}, {0x03000009, 1}};
    for (const auto &u : ubwc) entryAdd(e, u[0], 0, kPayloadU32, true, u[1]);
    if (!queueWrite(e.words, e.bytes)) return fail(StInitSent, -28);
    entryBegin(e);
    entryAdd(e, kPropImageVersion, kHostResponse | kHostIntr | kHostGet, kPayloadNone, false, 0);
    if (!queueWrite(e.words, e.bytes)) return fail(StInitSent, -28);
    unsigned ifpc = 1;   // x910-iris-ifpc=0: the core is not told to collapse between frames (a lever, as x910-iris-hwmode)
    PE_parse_boot_argn("x910-iris-ifpc", &ifpc, sizeof ifpc);
    entryBegin(e);
    entryAdd(e, kPropIfpc, 0, kPayloadU32, true, ifpc ? 1 : 0);
    if (!queueWrite(e.words, e.bytes)) return fail(StInitSent, -28);
    stage(StInitSent);
    x910_iris_stats[18] = -1;
    for (unsigned ms = 0; ms < 3000 && !gInitFailed && !(gInitDone && gVersion); ms += 2) {service(); IOSleep(2);}
    x910_iris_stats[14] = (int32_t)rd(gIris, kCtrlStatus);
    if (gInitFailed || !gInitDone) {
        // The firmware's own failure text, if it left one in the SFR page (after the size word).
        const char *sfr = reinterpret_cast<const char *>(const_cast<uint8_t *>(gWin)) + kSfrOffset + 4;
        const size_t n = strnlen(sfr, 120);
        if (n) {appendDebug(sfr, n); printf("x910-iris: sfr: %.120s\n", sfr);}
        return fail(StInitDone, gInitFailed ? -5 : -60);
    }
    stage(gVersion ? StVersion : StInitDone);
    return true;
}

// ================================================= stage 2 (iris2): decode sessions =================================================
// One H.264 decode session per user client, as ~/x910-work/iris-ref/SESSION-SPEC.md words it (taken from Linux drivers/media/platform/
// qcom/iris): open + codec, the bitstream port's properties and work buffers, start; the firmware's settings change with the stream's
// real size starts the picture port (split mode: reference pictures in work buffers of ours, linear NV12 copies in the output
// buffers). Every buffer lives in the DMA window; the client writes access units (Annex B) through the user client and reads pictures
// from a read-only mapping of the session's output buffers.
//
// Locking: gLock guards the command queue, the window's ranges and all session state. The core thread reads the firmware's queues
// under it (woken by the core's interrupt, SPI 174, and by a 2 ms deadline while a session is open); clients sleep on their session.
//
// User client (X910VideoDecoderUserClient of service X910VideoDecoder), selectors:
//   0 open     scalars in: codec (1 = H.264), width, height (as the stream declares them)
//   1 decode   scalars in: timestamp (opaque, comes back with the picture), flags (0); structure in: one access unit, Annex B
//   2 dequeue  scalar in: wait in ms; structure out: X910IrisFrame
//   3 release  scalars in: index, generation (the picture's buffer goes back to the firmware)
//   4 drain    every picture still inside comes out, then dequeue reports status 2 once and decoding goes on
//   5 close
//   6 stats    structure out: 16 u32 (x910_iris_dec)
//   8 copy     scalars in: index, generation, plane (0 luma, 1 chroma), bytes per row of the destination; structure out: the
//              visible rows of that plane of a dequeued picture, each at row * bytes-per-row (for clients whose sandbox does not
//              let them map the output buffers: videocodecd gets KERN_DENIED)
//   7 log      structure in: text (a line for /chosen x910-iris-vt; no session needed: the plug-in's registration reports through it)
// clientMemoryForType(0): the session's output buffers, read only; a picture is at X910IrisFrame.offset.
struct X910IrisFrame {
    uint32_t status;       // 0 picture, 1 nothing yet, 2 end of a drain, 3 the session failed (failure = the firmware's packet type),
                           // 4 the access unit with timestamp pts gave no picture (the firmware's HFI_PROP_NO_OUTPUT)
    uint32_t index, generation, offset, dataSize, width, height, stride, scanlines, cropLeft, cropTop, picture, flags, regionBytes, failure, reserved;
    uint64_t pts;
};

constexpr uint32_t kCmdOpen = 0x01000003, kCmdClose = 0x01000004, kCmdStart = 0x01000005, kCmdStop = 0x01000006, kCmdDrain = 0x01000007;
constexpr uint32_t kCmdResume = 0x01000008, kCmdBuffer = 0x01000009, kCmdSubscribe = 0x0100000B, kCmdSettingsChange = 0x0100000C;
constexpr uint32_t kPropCodec = 0x03000100, kPropColorFormat = 0x03000101, kPropResolution = 0x03000103, kPropLinearStride = 0x03000104;
constexpr uint32_t kPropCrop = 0x03000105, kPropProfile = 0x03000107, kPropLevel = 0x03000108, kPropTier = 0x03000109, kPropStage = 0x0300010a;
constexpr uint32_t kPropPipe = 0x0300010b, kPropBitDepth = 0x0300010f, kPropCodedFrames = 0x03000120, kPropCabac = 0x03000121;
constexpr uint32_t kPropHostMaxCount = 0x03000123, kPropMinOutput = 0x03000124, kPropPoc = 0x03000128, kPropColorInfo = 0x03000155;
constexpr uint32_t kPropPictureType = 0x03000162, kPropDefaultHeader = 0x03000168, kPropRap = 0x03000169, kPropNoOutput = 0x0300016a;
constexpr uint32_t kPropAv1OpPoint = 0x03000182, kPropOpbEnable = 0x03000184, kPropAv1Drap = 0x03000189, kPropComvCount = 0x03000193;
constexpr uint32_t kInfoCorrupt = 0x06000002, kInfoOverflow = 0x06000004, kInfoDrainLast = 0x06000006, kInfoPscLast = 0x06000007;
constexpr uint32_t kPortNone = 0, kPortBitstream = 1, kPortRaw = 2;
constexpr uint32_t kStructure = 5, kU32Enum = 9, kPacked32 = 0xa, kU32Array = 0xb, kPacked64 = 0xd;
constexpr uint32_t kBufBitstream = 1, kBufRaw = 2, kBufPartial = 5, kBufDpb = 6, kBufBin = 7, kBufLine = 8, kBufComv = 0xA, kBufNonComv = 0xB, kBufPersist = 0xC;
constexpr uint32_t kFwLast = 0x10000000, kFwPscLast = 0x20000000, kRI = 3, kRIN = 7, kNonSecure = 0x200;
constexpr unsigned kIn = 4, kOut = 32, kInternal = 64, kSessions = 6, kRanges = 128, kExtraOut = 3, kDropped = 32;
constexpr uint32_t kInBytes = 0x6C0000;   // iris_dec_bitstream_buffer_size up to 4K content: the largest access unit taken
// vweb6: Linux's 6.75 MiB for every bitstream buffer made a session cost 27 MiB before its first picture, and three 1080p tabs
// filled the window. An access unit is far smaller: 2 MiB up to 1080p, 4 MiB above (the firmware took the 1080p60 test stream's
// units from buffers declared at their real size).
uint32_t inBytesFor(uint32_t w, uint32_t h) {return ((w + 15) / 16) * ((h + 15) / 16) <= 8704 ? (2u << 20) : (4u << 20);}

enum BufState : uint8_t {BufNone = 0, BufHost = 1, BufQueued = 2, BufReady = 3, BufClient = 4, BufReleasing = 5};
struct Buf {uint32_t at, bytes, type, index; uint8_t state;};
struct Picture {uint64_t pts; uint32_t size, picture, flags, seq;};
struct Session {
    bool live, inputStarted, rawStarted, inputPaused, change, stoppingRaw, draining, eos, failed, subscribedRaw, closeDone, closing;
    uint32_t sid, codec, failure, stopDone;
    uint32_t extraProperty, extraValue, extraPort;   // one more property before the bitstream port starts (open's optional scalars)
    uint32_t w, h;                                   // the coded size the work buffers are sized for
    uint32_t resolution, cropA, cropB, bitDepth, codedFrames, fwMin, poc, profile, level, color;   // told to, then reported by, the firmware
    uint32_t ow, oh, visibleW, visibleH, cropLeft, cropTop;   // the running output format
    uint32_t outCount, outBytes, outAt, outRegion, generation, nextSeq;
    Buf in[kIn], out[kOut], internal[kInternal];
    Picture picture[kOut];
    uint64_t inPts[kIn], dropped[kDropped];   // dropped: timestamps of access units that gave no picture, a ring
    uint32_t dropHead, dropCount;
};
struct Range {uint32_t at, bytes;};
struct Core {Range free[kRanges]; unsigned freeCount; Session session[kSessions]; uint32_t nextSid;};
Core *gCore;
IOLock *gLock;
volatile uint32_t gIrqEvents;
volatile bool gPublishSoon;

// ---- the window's ranges (4 KiB granules; offset 0 is never handed out: the queues live there) ----
uint32_t rangeAlloc(uint32_t bytes) {
    bytes = (bytes + 0xfff) & ~0xfffu;
    for (unsigned i = 0; bytes && i < gCore->freeCount; ++i) {
        Range &r = gCore->free[i];
        if (r.bytes < bytes) continue;
        const uint32_t at = r.at;
        r.at += bytes; r.bytes -= bytes;
        if (!r.bytes) {for (unsigned k = i + 1; k < gCore->freeCount; ++k) gCore->free[k - 1] = gCore->free[k]; --gCore->freeCount;}
        x910_iris_dec[9] = x910_iris_dec[9] + bytes;
        return at;
    }
    x910_iris_dec[10] = x910_iris_dec[10] + 1;
    return 0;
}
void rangeFree(uint32_t at, uint32_t bytes) {
    bytes = (bytes + 0xfff) & ~0xfffu;
    if (!at || !bytes) return;
    x910_iris_dec[9] = x910_iris_dec[9] - bytes;
    Range *f = gCore->free;
    unsigned i = 0, &n = gCore->freeCount;
    while (i < n && f[i].at < at) ++i;
    if (i > 0 && f[i - 1].at + f[i - 1].bytes == at) {
        f[i - 1].bytes += bytes;
        if (i < n && f[i - 1].at + f[i - 1].bytes == f[i].at) {
            f[i - 1].bytes += f[i].bytes;
            for (unsigned k = i + 1; k < n; ++k) f[k - 1] = f[k];
            --n;
        }
        return;
    }
    if (i < n && at + bytes == f[i].at) {f[i].at = at; f[i].bytes += bytes; return;}
    if (n == kRanges) return;   // the list is full: the range is lost until the next boot
    for (unsigned k = n; k > i; --k) f[k] = f[k - 1];
    f[i] = {at, bytes};
    ++n;
}

// ---- entries to the firmware: one header and one packet each ----
bool sendEntry(uint32_t headerSession, uint32_t type, uint32_t flags, uint32_t info, uint32_t port, const uint32_t *payload, uint32_t words) {
    uint32_t e[16 + 32];
    if (words > 32) return false;
    const uint32_t bytes = 64 + words * 4;
    e[0] = bytes; e[1] = headerSession; e[2] = gHeaderId++; e[3] = e[4] = e[5] = e[6] = 0; e[7] = 1;
    e[8] = 32 + words * 4; e[9] = type; e[10] = flags; e[11] = info; e[12] = port; e[13] = gPacketId++; e[14] = e[15] = 0;
    for (uint32_t i = 0; i < words; ++i) e[16 + i] = payload[i];
    if (queueWrite(e, bytes)) return true;
    x910_iris_dec[10] = x910_iris_dec[10] + 1;
    return false;
}
bool sendU32(Session &s, uint32_t type, uint32_t info, uint32_t port, uint32_t value, uint32_t flags = 0) {
    return sendEntry(s.sid, type, flags, info, port, &value, 1);
}
bool sendBuffer(Session &s, uint32_t port, uint32_t packetFlags, const Buf &b, uint32_t bufferBytes, uint32_t dataBytes, uint64_t pts, uint32_t bufferFlags) {
    uint32_t p[16] = {b.type, b.index, gIova + b.at, 0, 0, bufferBytes, 0, dataBytes, (uint32_t)pts, (uint32_t)(pts >> 32), bufferFlags, 0, 0, 0, 0, 0};
    return sendEntry(s.sid, kCmdBuffer, packetFlags, kStructure, port, p, 16);
}
void wakeClients(Session &s) {IOLockWakeup(gLock, &s, false);}
void sessionFail(Session &s, uint32_t type) {
    if (!s.failed) {x910_iris_dec[7] = x910_iris_dec[7] + 1; x910_iris_dec[8] = type; printf("x910-iris: session %x failed (%x)\n", s.sid, type);}
    s.failed = true; s.failure = type;
    wakeClients(s);
}

// ---- work buffer sizes, H.264 (iris_vpu_buffer.c/.h; checked against the reference's values for 1920x1088 and 3840x2160) ----
uint32_t up(uint32_t x, uint32_t a) {return (x + a - 1) / a * a;}
uint32_t cdiv(uint32_t x, uint32_t a) {return (x + a - 1) / a;}
uint32_t umin(uint32_t a, uint32_t b) {return a < b ? a : b;}
uint32_t umax(uint32_t a, uint32_t b) {return a > b ? a : b;}
constexpr uint32_t kPipes = 4;
uint32_t sizeBin(uint32_t w, uint32_t h) {
    const uint32_t aw = up(w, 16), ah = up(h, 16), yuv = aw * ah <= 942080 ? 1413120 : (aw * ah * 3) >> 1;
    return up(yuv * 1 / kPipes, 256) * kPipes + up(yuv * 3 / kPipes, 256) * kPipes;
}
uint32_t sizeComv(uint32_t w, uint32_t h, uint32_t n) {
    const uint32_t wm = cdiv(w, 16), half = (cdiv(h, 16) + 1) >> 1;
    const uint32_t zero = up(up(up(wm << 2, 16) * half, 64) << 1, 512);
    return (up(up(up(wm << 7, 16) * half, 64) << 1, 512) + zero + 512) * n + 512;
}
uint32_t sizeNonComv(uint32_t h) {
    const uint32_t k = umin(cdiv(up(h, 32), 16) * 48, 1800);
    return up(up(k * 128, 256) + up(umin(k * 512, 1048576), 256) + up(32 * 2048, 256), 256);
}
uint32_t sizeLine(uint32_t w, uint32_t h) {
    uint32_t core = up(640 * up(w, 16) * 3, 256) + up(64 * cdiv(w, 16), 256) + up(64 * cdiv(h, 16), 256) * kPipes + up(16 * cdiv(w, 16), 256) +
                    up(16 * cdiv(h, 16), 256) * kPipes + up(384 * cdiv(w, 16), 256) + up(cdiv(w, 16) << 7, 256) + up(up(h, 16) * 32, 256) * 2 +
                    up(cdiv(w, 64) * cdiv(h, 64) * 128, 256);
    core = up(core, 256);
    const uint32_t top = umax(up(up(w, 32) / 32 * 256, 256) + 31 * 256, 32 * up(h, 8)), left = up((up(h, 8) / 2) * 64, 32);
    return up(core + top + top + left + left, 256);
}
uint32_t sizePartial(uint32_t w, uint32_t h) {
    const uint32_t i8 = up(up(w, 128) * up(h, 32), 4096) + up(up(w, 128) * up((h + 1) >> 1, 32), 4096) + up(up((w + 31) / 32, 64) * up((h + 7) / 8, 16), 4096) +
                        up(up((((w + 1) >> 1) + 15) / 16, 64) * up((((h + 1) >> 1) + 7) / 8, 16), 4096);
    const uint32_t s10 = up(up(w, 192) * 4 / 3, 256);
    const uint32_t i10 = up(s10 * up(h, 16), 4096) + up(s10 * up((h + 1) >> 1, 16), 4096) + up(up((w + 47) / 48, 64) * up((h + 3) / 4, 16), 4096) +
                         up(up((((w + 1) >> 1) + 23) / 24, 64) * up((((h + 1) >> 1) + 3) / 4, 16), 4096);
    return up(umax(i8, i10), 256);
}
uint32_t sizeDpb(uint32_t w, uint32_t h) {
    const uint32_t ow = up(w, 128), oh = up(h, 32);
    return up(up(up(cdiv(ow, 32), 64) * up(cdiv(oh, 8), 16), 4096) + up(ow * oh, 4096) + up(up(cdiv(ow / 2, 16), 64) * up(cdiv(oh / 2, 8), 16), 4096) +
              up(ow * up(oh / 2, 32), 4096), 4096);
}
uint32_t sizeOut(uint32_t w, uint32_t h) {
    const uint32_t ow = up(w, 128), oh = up(h, 32);
    return up(ow * oh + ow * up((oh + 1) >> 1, 16), 4096);
}
constexpr uint32_t kSizePersist = 498176;

// ---- work buffers ----
uint32_t internalPort(uint32_t type) {return type == kBufPersist ? kPortNone : type == kBufDpb ? kPortRaw : kPortBitstream;}
bool internalQueue(Session &s, Buf &b) {
    if (!sendBuffer(s, internalPort(b.type), kHostIntr, b, b.bytes, 0, 0, kNonSecure)) return false;
    b.state = BufQueued;
    return true;
}
bool internalCreate(Session &s, uint32_t type, uint32_t index, uint32_t bytes, bool queueNow) {
    if (!bytes) return true;
    Buf *slot = nullptr;
    for (Buf &b : s.internal) if (b.state == BufNone) {slot = &b; break;}
    const uint32_t at = slot ? rangeAlloc(bytes) : 0;
    if (!at) return false;
    *slot = {at, bytes, type, index, BufHost};
    return !queueNow || internalQueue(s, *slot);
}
bool isInputInternal(uint32_t type) {return type == kBufBin || type == kBufComv || type == kBufNonComv || type == kBufLine || type == kBufPartial;}
// BIN, COMV (its count first), NON_COMV, LINE, PARTIAL for the session's current size, created and queued.
bool inputInternals(Session &s) {
    const uint32_t n = s.fwMin ? s.fwMin : 4;
    return internalCreate(s, kBufBin, 0, sizeBin(s.w, s.h), true) && sendU32(s, kPropComvCount, kPayloadU32, kPortBitstream, n) &&
           internalCreate(s, kBufComv, 0, sizeComv(s.w, s.h, n), true) && internalCreate(s, kBufNonComv, 0, sizeNonComv(s.h), true) &&
           internalCreate(s, kBufLine, 0, sizeLine(s.w, s.h), true) && internalCreate(s, kBufPartial, 0, sizePartial(s.w, s.h), true);
}
uint32_t stageOf(uint32_t w, uint32_t h) {return cdiv(h, 16) * cdiv(w, 16) < 3600 && w < 1280 && h < 1280 ? 1 : 2;}

// ---- the bitstream port: open, properties, work buffers, start (SESSION-SPEC sections 1, 2, 3.6, 4.1) ----
bool startInput(Session &s) {
    const uint32_t sid = s.sid, one = 1;
    bool ok = sendEntry(0, kCmdOpen, kRI, kPayloadU32, kPortNone, &sid, 1) && sendU32(s, kPropCodec, kU32Enum, kPortNone, s.codec) &&
              sendU32(s, kPropDefaultHeader, kPayloadU32, kPortBitstream, 0);
    const uint32_t crop[2] = {s.cropA, s.cropB};
    ok = ok && sendU32(s, kPropResolution, kPayloadU32, kPortBitstream, s.resolution) && sendEntry(s.sid, kPropCrop, 0, kPacked64, kPortBitstream, crop, 2) &&
         sendU32(s, kPropBitDepth, kPayloadU32, kPortBitstream, s.bitDepth) && sendU32(s, kPropCodedFrames, kPayloadU32, kPortBitstream, s.codedFrames) &&
         sendU32(s, kPropMinOutput, kPayloadU32, kPortBitstream, 4) && sendU32(s, kPropPoc, kPayloadU32, kPortBitstream, s.poc) &&
         sendU32(s, kPropProfile, kU32Enum, kPortBitstream, s.profile) && sendU32(s, kPropLevel, kU32Enum, kPortBitstream, s.level) &&
         sendU32(s, kPropColorInfo, kPacked32, kPortBitstream, s.color);
    // The capability setters, exactly the list Linux sends for every decode session (most rows are another codec's defaults).
    const uint32_t caps[16][4] = {
        {kPropProfile, kU32Enum, kPortRaw, 4}, {kPropProfile, kU32Enum, kPortRaw, 0}, {kPropProfile, kU32Enum, kPortRaw, 0}, {kPropLevel, kU32Enum, kPortRaw, 18},
        {kPropLevel, kU32Enum, kPortRaw, 11}, {kPropLevel, kU32Enum, kPortRaw, 11}, {kPropProfile, kU32Enum, kPortRaw, 0}, {kPropLevel, kU32Enum, kPortRaw, 17},
        {kPropTier, kPayloadU32, kPortBitstream, 0}, {kPropAv1Drap, kPayloadU32, kPortBitstream, 0}, {kPropAv1OpPoint, kPayloadU32, kPortBitstream, 0},
        {kPropHostMaxCount, kPayloadU32, kPortBitstream, 64}, {kPropStage, kPayloadU32, kPortNone, stageOf(s.w, s.h)}, {kPropPipe, kPayloadU32, kPortNone, kPipes},
        {kPropRap, kPayloadU32, kPortBitstream, 1}, {kPropTier, kU32Enum, kPortRaw, 1}};
    for (const auto &c : caps) ok = ok && sendU32(s, c[0], c[1], c[2], c[3]);
    // vid1: pictures in decode order, each as soon as it is decoded (x910-iris-dorder, default 1). VideoToolbox's clients reorder by
    // timestamp themselves (the software decoder also emits in decode order) and a preroll or a paused player waits for the one
    // frame it sent; a drain to force it out loses the references (irisdec with a drain after one unit: corrupt pictures until the
    // next IDR). HFI_PROP_DECODE_ORDER_OUTPUT is not in the mainline headers: 0x0300015a is the downstream driver's value (recalled);
    // a firmware that refuses it answers with a session error, visible at once.
    if (s.extraProperty) ok = ok && sendU32(s, s.extraProperty, kPayloadU32, s.extraPort, s.extraValue);
    // prop1 (a sweep of neighbouring ids with irisdec's extra property): 0x0300015a changes nothing; 0x0300015b = 1 on the bitstream
    // port is the one: pictures come out in decode order (0 of 60 out of order, against 20).
    unsigned decodeOrder = 1;
    PE_parse_boot_argn("x910-iris-dorder", &decodeOrder, sizeof decodeOrder);
    if (decodeOrder && !s.extraProperty) ok = ok && sendU32(s, 0x0300015b, kPayloadU32, kPortBitstream, 1);
    ok = ok && internalCreate(s, kBufPersist, 0, kSizePersist, true) && inputInternals(s);
    const uint32_t change[10] = {1, kPropResolution, kPropCrop, kPropBitDepth, kPropCodedFrames, kPropMinOutput, kPropPoc, kPropProfile, kPropLevel, kPropColorInfo};
    const uint32_t property[2] = {2, kPropNoOutput};
    ok = ok && sendEntry(s.sid, kCmdSubscribe, kRI, kU32Array, kPortBitstream, change, 10) &&
         sendEntry(s.sid, kCmdSubscribe, kRI, kU32Array, kPortBitstream, property, 2) && sendEntry(s.sid, kCmdStart, kRI, kPayloadNone, kPortBitstream, nullptr, 0);
    for (unsigned i = 0; ok && i < kIn; ++i) {
        const uint32_t bytes = inBytesFor(s.w, s.h), at = rangeAlloc(bytes);
        if (!at) {ok = false; break;}
        s.in[i] = {at, bytes, kBufBitstream, i, BufHost};
    }
    (void)one;
    s.inputStarted = ok;
    return ok;
}

// ---- the picture port, after a settings change (SESSION-SPEC 4.5, steps A to J) ----
bool startOutput(Session &s) {
    s.w = s.resolution >> 16; s.h = s.resolution & 0xffff;
    if (s.w < 96 || s.h < 96 || s.w > 8192 || s.h > 8192) return false;
    s.ow = up(s.w, 128); s.oh = up(s.h, 32);
    s.cropLeft = s.cropA >> 16; s.cropTop = s.cropA & 0xffff;
    s.visibleW = s.w - (s.cropB >> 16) - s.cropLeft; s.visibleH = s.h - (s.cropB & 0xffff) - s.cropTop;
    const uint32_t n = s.fwMin ? s.fwMin : 4, stride[2] = {s.ow << 16 | s.oh, s.ow << 16 | (s.oh / 2)};
    // A: the picture format: split mode, linear NV12, its stride and scan lines.
    bool ok = sendU32(s, kPropOpbEnable, kPayloadU32, kPortRaw, 1) && sendU32(s, kPropColorFormat, kU32Enum, kPortRaw, 1) &&
              sendEntry(s.sid, kPropLinearStride, 0, kPacked64, kPortRaw, stride, 2);
    // B: reference buffers the firmware handed back are gone already (freed on their response); a new set, queued in step I.
    for (uint32_t i = 0; ok && i < n; ++i) ok = internalCreate(s, kBufDpb, i, sizeDpb(s.w, s.h), false);
    // C: the bitstream port's work buffers again, for the reported size and count: release requests for the old set, then the new.
    for (Buf &b : s.internal)
        if (ok && b.state == BufQueued && isInputInternal(b.type)) {
            ok = sendBuffer(s, kPortBitstream, kRI, b, b.bytes, 0, 0, kNonSecure | 1);
            b.state = BufReleasing;
        }
    ok = ok && inputInternals(s);
    // D, E: stage and pipes again; the bitstream port, paused by the settings change, goes on.
    ok = ok && sendU32(s, kPropStage, kPayloadU32, kPortNone, stageOf(s.w, s.h)) && sendU32(s, kPropPipe, kPayloadU32, kPortNone, kPipes);
    if (ok && s.inputStarted && s.inputPaused) {ok = sendU32(s, kCmdResume, kPayloadU32, kPortBitstream, kCmdSettingsChange, kRI); s.inputPaused = false;}
    // F: once per session: the same subscription on the picture port and the nine reported values set back there.
    if (ok && !s.subscribedRaw) {
        const uint32_t change[10] = {1, kPropResolution, kPropCrop, kPropBitDepth, kPropCodedFrames, kPropMinOutput, kPropPoc, kPropProfile, kPropLevel, kPropColorInfo};
        const uint32_t crop[2] = {s.cropA, s.cropB};
        ok = sendEntry(s.sid, kCmdSubscribe, kRI, kU32Array, kPortRaw, change, 10) && sendU32(s, kPropResolution, kPayloadU32, kPortRaw, s.resolution) &&
             sendEntry(s.sid, kPropCrop, 0, kPacked64, kPortRaw, crop, 2) && sendU32(s, kPropBitDepth, kPayloadU32, kPortRaw, s.bitDepth) &&
             sendU32(s, kPropCodedFrames, kPayloadU32, kPortRaw, s.codedFrames) && sendU32(s, kPropMinOutput, kPayloadU32, kPortRaw, n) &&
             sendU32(s, kPropPoc, kPayloadU32, kPortRaw, s.poc) && sendU32(s, kPropProfile, kPayloadU32, kPortRaw, s.profile) &&
             sendU32(s, kPropLevel, kPayloadU32, kPortRaw, s.level) && sendU32(s, kPropColorInfo, kPayloadU32, kPortRaw, s.color);
        s.subscribedRaw = ok;
    }
    // G, H: the per-picture properties, start.
    const uint32_t property[3] = {2, kPropPictureType, kPropCabac};
    ok = ok && sendEntry(s.sid, kCmdSubscribe, kRI, kU32Array, kPortRaw, property, 3) && sendEntry(s.sid, kCmdStart, kRI, kPayloadNone, kPortRaw, nullptr, 0);
    s.rawStarted = ok;
    // I: the reference buffers.
    for (Buf &b : s.internal) if (ok && b.state == BufHost && b.type == kBufDpb) ok = internalQueue(s, b);
    // J: the output buffers, one region (the client maps it): the firmware's count and a few more for pictures the client holds.
    if (ok) {
        s.outCount = umin(n + kExtraOut, kOut);
        s.outBytes = sizeOut(s.w, s.h);
        s.outRegion = s.outCount * s.outBytes;
        s.outAt = rangeAlloc(s.outRegion);
        ok = s.outAt != 0;
        ++s.generation;
    }
    for (uint32_t i = 0; ok && i < s.outCount; ++i) {
        s.out[i] = {s.outAt + i * s.outBytes, s.outBytes, kBufRaw, i, BufHost};
        ok = sendBuffer(s, kPortRaw, kHostIntr, s.out[i], s.outBytes, 0, 0, kNonSecure);
        if (ok) s.out[i].state = BufQueued;
    }
    printf("x910-iris: session %x output %ux%u (visible %ux%u) min %u, %u buffers of %u, ok %d\n", s.sid, s.ow, s.oh, s.visibleW, s.visibleH, n, s.outCount,
           s.outBytes, ok);
    return ok;
}
void requeueHostOutputs(Session &s) {
    for (uint32_t i = 0; i < s.outCount; ++i)
        if (s.out[i].state == BufHost && s.rawStarted && !s.stoppingRaw && sendBuffer(s, kPortRaw, kHostIntr, s.out[i], s.outBytes, 0, 0, kNonSecure))
            s.out[i].state = BufQueued;
}
void freeOutputs(Session &s) {
    for (Buf &b : s.out) b.state = BufNone;
    if (s.outAt) rangeFree(s.outAt, s.outRegion);
    s.outAt = 0; s.outRegion = 0; s.outCount = 0;
}

// ---- the firmware's entries for a session (SESSION-SPEC 1.3, 4.3, 5) ----
void pscLast(Session &s) {
    // The old sequence is out: the picture port stops, and its answer starts it again for the new size.
    if (s.change && s.rawStarted && !s.stoppingRaw && sendEntry(s.sid, kCmdStop, kRIN, kPayloadNone, kPortRaw, nullptr, 0)) s.stoppingRaw = true;
}
void bufferPacket(Session &s, const uint32_t *p, uint32_t picture, bool noOutput) {
    const uint32_t *b = p + 8, type = b[0], index = b[1], base = b[2], size = b[7], flags = b[10];
    if (type == kBufBitstream) {
        if (index < kIn && s.in[index].state == BufQueued) {
            if (!s.nextSeq && !s.rawStarted) printf("x910-iris: session %x input %u done\n", s.sid, index);
            s.in[index].state = BufHost;
            if (noOutput && s.dropCount < kDropped) {
                s.dropped[(s.dropHead + s.dropCount++) % kDropped] = s.inPts[index];
                x910_iris_dec[11] = x910_iris_dec[11] + 1;
            }
        }
        return;
    }
    if (type == kBufRaw) {
        if (index >= s.outCount || s.out[index].state != BufQueued || base != gIova + s.out[index].at) return;   // late, or of an old set
        Buf &o = s.out[index];
        if (flags & kFwLast) s.eos = true;
        if (size && !(picture & 0x40)) {
            if (!s.nextSeq) printf("x910-iris: session %x first picture: buffer %u, %u bytes, type %x\n", s.sid, index, size, picture);
            s.picture[index] = {(uint64_t)b[9] << 32 | b[8], size, picture, flags, s.nextSeq++};
            o.state = BufReady;
            x910_iris_dec[5] = x910_iris_dec[5] + 1;
        } else {
            o.state = BufHost;
            if (!(flags & (kFwLast | kFwPscLast))) requeueHostOutputs(s);
        }
        if (flags & kFwPscLast) pscLast(s);
        return;
    }
    // A work buffer comes back (asked for, or handed back when its port stops): its memory is free again.
    for (Buf &w : s.internal)
        if (w.state != BufNone && w.type == type && gIova + w.at == base) {rangeFree(w.at, w.bytes); w.state = BufNone; return;}
}
void sessionEntry(const uint32_t *entry, uint32_t bytes) {
    if (!gCore) return;
    Session *found = nullptr;
    for (Session &c : gCore->session) if (c.live && c.sid == entry[1]) found = &c;
    if (!found) return;
    Session &s = *found;
    uint32_t reported[10] = {s.resolution, s.cropA, s.cropB, s.bitDepth, s.codedFrames, s.fwMin ? s.fwMin : 4, s.poc, s.profile, s.level, s.color};
    uint32_t picture = 0;
    bool last = false, psc = false, noOutput = false;
    // Errors, information and properties first, whatever their place in the entry; then the commands they describe.
    for (unsigned pass = 0; pass < 2; ++pass) {
        uint32_t at = 32;
        for (uint32_t i = 0; i < entry[7] && at + 32 <= bytes; ++i) {
            const uint32_t *p = entry + at / 4, size = p[0], type = p[1], flags = p[2], port = p[4];
            if (size < 32 || size > bytes - at) {sessionFail(s, 0xbad00001); return;}
            const uint32_t words = (size - 32) / 4, *v = p + 8;
            if (!pass) {
                if ((flags & 4) || (type > 0x04000000 && type < 0x04ffffff)) {sessionFail(s, type); return;}
                if (type == kInfoDrainLast) last = true;
                else if (type == kInfoPscLast) psc = true;
                else if (type == kInfoCorrupt || type == kInfoOverflow) picture |= 0x80000000u;   // shown anyway; the client may drop it
                else if (type == kPropNoOutput) noOutput = true;
                else if (type > 0x03000000 && type < 0x03ffffff && !(flags & 2) && words) {
                    if (type == kPropResolution) reported[0] = v[0];
                    else if (type == kPropCrop && words >= 2) {reported[1] = v[0]; reported[2] = v[1];}
                    else if (type == kPropBitDepth) reported[3] = v[0];
                    else if (type == kPropCodedFrames) reported[4] = v[0];
                    else if (type == kPropMinOutput) reported[5] = v[0];
                    else if (type == kPropPoc) reported[6] = v[0];
                    else if (type == kPropProfile) reported[7] = v[0];
                    else if (type == kPropLevel) reported[8] = v[0];
                    else if (type == kPropColorInfo) reported[9] = v[0];
                    else if (type == kPropPictureType) picture = (picture & 0x80000000u) | (v[0] & 0x7fffffffu);
                }
            } else if (type == kCmdBuffer) {
                if (p[3] == kStructure && size >= 96 && (port == kPortBitstream || port == kPortRaw)) bufferPacket(s, p, picture, noOutput);
                else if (p[3] == kStructure && size < 96) {sessionFail(s, 0xbad00002); return;}
            } else if (type == kCmdSettingsChange && port == kPortBitstream) {
                s.resolution = reported[0]; s.cropA = reported[1]; s.cropB = reported[2]; s.bitDepth = reported[3]; s.codedFrames = reported[4];
                s.fwMin = reported[5]; s.poc = reported[6]; s.profile = reported[7]; s.level = reported[8]; s.color = reported[9];
                s.inputPaused = true;
                x910_iris_dec[6] = x910_iris_dec[6] + 1;
                printf("x910-iris: session %x settings change: %x crop %x %x depth %x min %u profile %u level %u\n", s.sid, s.resolution, s.cropA, s.cropB,
                       s.bitDepth, s.fwMin, s.profile, s.level);
                if (s.bitDepth != 0x00080008 || !(s.codedFrames & 1)) {sessionFail(s, 0xbad00003); return;}   // 10 bit and interlaced: not yet
                if (s.rawStarted) s.change = true;
                else if (!startOutput(s)) {sessionFail(s, 0xbad00004); return;}
            } else if (type == kCmdStop) {
                s.stopDone |= 1u << port;
                if (port == kPortBitstream) s.inputStarted = false;
                if (port == kPortRaw) {
                    s.rawStarted = false; s.stoppingRaw = false;
                    freeOutputs(s);
                    if (s.change && !s.closing) {
                        s.change = false;
                        if (!startOutput(s)) {sessionFail(s, 0xbad00005); return;}
                    }
                }
            } else if (type == kCmdClose) {
                if (flags & kFwSuccess) s.closeDone = true;
            } else if (type == kCmdDrain) {
                if (flags & kFwSuccess) s.inputPaused = true;
                else {sessionFail(s, 0xbad00006); return;}
            }
            at += (size + 3) & ~3u;
        }
    }
    if (last) s.eos = true;
    if (psc) pscLast(s);
    wakeClients(s);
}

// ---- client calls (gLock held unless said) ----
template <typename Condition> bool waitFor(Session &s, uint32_t ms, Condition condition) {
    uint64_t deadline;
    clock_interval_to_deadline(ms, kMillisecondScale, &deadline);
    while (!condition()) {
        if (!ms || IOLockSleepDeadline(gLock, &s, *reinterpret_cast<AbsoluteTime *>(&deadline), THREAD_UNINT) == THREAD_TIMED_OUT) return condition();
    }
    return true;
}
Session *sessionOpen(uint32_t codec, uint32_t width, uint32_t height, uint32_t extraProperty, uint32_t extraValue, uint32_t extraPort) {
    if (codec != 1 || width < 96 || height < 96 || width > 4096 || height > 4096 || x910_iris_stats[0] < StInitDone) return nullptr;
    Session *slot = nullptr;
    for (Session &c : gCore->session) if (!c.live && !slot) slot = &c;
    if (!slot) return nullptr;
    {
        // Room for the whole session, or none of it: a session that ran out of window at its settings change stalled its player,
        // while a refused open makes VideoToolbox take the software decoder. The estimate: bitstream buffers, the work buffers
        // twice (the old set is still there while the new one is queued), 8 reference and 11 output pictures.
        const uint32_t w = up(width, 16), h = up(height, 16);
        const uint64_t need = (uint64_t)kIn * inBytesFor(w, h) + kSizePersist + 2ull * (sizeBin(w, h) + sizeComv(w, h, 8) + sizeNonComv(h) + sizeLine(w, h) + sizePartial(w, h)) +
                              8ull * sizeDpb(w, h) + 11ull * sizeOut(w, h);
        uint64_t have = 0;
        for (unsigned i = 0; i < gCore->freeCount; ++i) have += gCore->free[i].bytes;
        if (need > have) {
            x910_iris_dec[10] = x910_iris_dec[10] + 1;
            printf("x910-iris: no room for a %ux%u session (%llu KiB needed, %llu free)\n", width, height, need >> 10, have >> 10);
            return nullptr;
        }
    }
    Session &s = *slot;
    bzero(&s, sizeof s);
    s.live = true; s.codec = codec;
    s.extraProperty = extraProperty; s.extraValue = extraValue; s.extraPort = extraPort;
    s.sid = 0x49520000u | (++gCore->nextSid & 0xffff);
    s.w = up(width, 16); s.h = up(height, 16);
    s.resolution = s.w << 16 | s.h; s.cropA = 0; s.cropB = (s.w - width) << 16 | (s.h - height);
    s.bitDepth = 0x00080008; s.codedFrames = 1; s.poc = 0; s.profile = 4; s.level = 18; s.color = 0x14000003;
    x910_iris_dec[2] = x910_iris_dec[2] + 1;
    printf("x910-iris: session %x open %ux%u\n", s.sid, s.w, s.h);
    const bool started = startInput(s);
    printf("x910-iris: session %x input started %d, window in use %u KiB\n", s.sid, started, x910_iris_dec[9] >> 10);
    if (!started) sessionFail(s, 0xbad00007);
    return &s;
}
void sessionClose(Session &s) {
    if (!s.live) return;
    s.closing = true;
    if (!gInitFailed) {
        // Stop each started port, then close; each answer is waited for (1 s, as Linux), none is required to free the memory.
        s.stopDone = 0;
        if (s.rawStarted && sendEntry(s.sid, kCmdStop, kRIN, kPayloadNone, kPortRaw, nullptr, 0)) waitFor(s, 1000, [&s] {return (s.stopDone & 4) != 0;});
        if (s.inputStarted && sendEntry(s.sid, kCmdStop, kRIN, kPayloadNone, kPortBitstream, nullptr, 0)) waitFor(s, 1000, [&s] {return (s.stopDone & 2) != 0;});
        if (sendEntry(s.sid, kCmdClose, kRIN, kPayloadNone, kPortNone, nullptr, 0)) waitFor(s, 1000, [&s] {return s.closeDone;});
    }
    freeOutputs(s);
    for (Buf &b : s.internal) if (b.state != BufNone) {rangeFree(b.at, b.bytes); b.state = BufNone;}
    for (Buf &b : s.in) if (b.state != BufNone) {rangeFree(b.at, b.bytes); b.state = BufNone;}
    s.live = false;
    printf("x910-iris: session %x closed (stop %x close %d), window in use %u KiB\n", s.sid, s.stopDone, s.closeDone, x910_iris_dec[9] >> 10);
    x910_iris_dec[3] = x910_iris_dec[3] + 1;
    wakeClients(s);
}

void irisIrq(void *) {
    const uint32_t status = rd(gIris, kIntrStatus);
    if (status & 8) wr(gIris, kIntrMask, rd(gIris, kIntrMask) | 8);   // the firmware's watchdog: the line would stay up
    wr(gIris, kA2hClear, 1);
    x910_iris_dec[1] = x910_iris_dec[1] + 1;
    __atomic_fetch_or(&gIrqEvents, status | 0x80000000u, __ATOMIC_RELEASE);
    thread_wakeup((event_t)&gIrqEvents);
}
bool anySession() {
    for (Session &c : gCore->session) if (c.live) return true;
    return false;
}
// The core thread: the firmware's queues, for ever.
void coreLoop() {
    for (unsigned tick = 0;; ++tick) {
        IOLockLock(gLock);
        const uint32_t events = __atomic_exchange_n(&gIrqEvents, 0, __ATOMIC_ACQ_REL);
        if (events & 8) {
            gInitFailed = true; x910_iris_stats[19] = 0x05000001;
            for (Session &c : gCore->session) if (c.live) sessionFail(c, 0x05000001);
        }
        service();
        if (gInitFailed) for (Session &c : gCore->session) if (c.live && !c.failed) sessionFail(c, (uint32_t)x910_iris_stats[19]);
        const bool busy = anySession();
        IOLockUnlock(gLock);
        if ((tick & 1023) == 0 || gPublishSoon) {gPublishSoon = false; publish();}
        if (__atomic_load_n(&gIrqEvents, __ATOMIC_ACQUIRE)) continue;
        assert_wait_timeout((event_t)&gIrqEvents, THREAD_UNINT, busy ? 2 : 500, kMillisecondScale);
        if (__atomic_load_n(&gIrqEvents, __ATOMIC_ACQUIRE)) {clear_wait(current_thread(), THREAD_AWAKENED); continue;}
        thread_block(THREAD_CONTINUE_NULL);
    }
}
}  // namespace

class X910VideoDecoder : public IOService {
    OSDeclareDefaultStructors(X910VideoDecoder)
public:
    bool startDecoder() {
        // The decode daemon and the media server are sandboxed against unknown user clients; the kernel lets these open this one.
        setProperty("NativeSandboxGrantProcess", "*");
        setProperty("IOUserClientClass", "X910VideoDecoderUserClient");
        setProperty("X910IrisFirmware", x910_iris_text);
        registerService();
        return true;
    }
};
OSDefineMetaClassAndStructors(X910VideoDecoder, IOService)

class X910VideoDecoderUserClient : public IOUserClient {
    OSDeclareDefaultStructors(X910VideoDecoderUserClient)
    Session *session = nullptr;
public:
    bool start(IOService *provider) override {return OSDynamicCast(X910VideoDecoder, provider) && IOUserClient::start(provider);}
    void closeSession() {
        IOLockLock(gLock);
        if (session) sessionClose(*session);
        session = nullptr;
        IOLockUnlock(gLock);
    }
    IOReturn clientClose() override {closeSession(); terminate(); return kIOReturnSuccess;}
    void stop(IOService *provider) override {closeSession(); IOUserClient::stop(provider);}
    IOReturn clientMemoryForType(UInt32, IOOptionBits *options, IOMemoryDescriptor **memory) override {
        IOLockLock(gLock);
        const uint32_t at = session ? session->outAt : 0, bytes = session ? session->outRegion : 0;
        IOLockUnlock(gLock);
        if (!at || !native_ufs_iris_md) return kIOReturnNotReady;
        IOMemoryDescriptor *part = IOSubMemoryDescriptor::withSubRange(native_ufs_iris_md, native_ufs_iris_md_offset + at, bytes, kIODirectionOut);
        if (!part) return kIOReturnNoMemory;
        *options = kIOMapReadOnly;
        *memory = part;   // the caller consumes the reference
        return kIOReturnSuccess;
    }
    IOReturn decode(IOExternalMethodArguments *args) {
        IOMemoryDescriptor *big = args->structureInputDescriptor;
        const uint64_t length = big ? big->getLength() : args->structureInputSize;
        if (!length || length > kInBytes || (!big && !args->structureInput)) return kIOReturnBadArgument;
        {
            IOLockLock(gLock);
            const uint32_t room = session ? session->in[0].bytes : 0;
            IOLockUnlock(gLock);
            if (length > room) return kIOReturnNoSpace;   // larger than this session's bitstream buffers
        }
        IOLockLock(gLock);
        Session *s = session;
        Buf *buffer = nullptr;
        if (s && !s->failed)
            waitFor(*s, 2000, [s, &buffer] {
                for (Buf &b : s->in) if (b.state == BufHost) {buffer = &b; return true;}
                return s->failed;
            });
        if (!s || s->failed || !buffer) {IOLockUnlock(gLock); return !s ? kIOReturnNotOpen : s->failed ? kIOReturnDeviceError : kIOReturnBusy;}
        buffer->state = BufClient;   // ours while the bytes are copied without the lock
        IOLockUnlock(gLock);
        uint8_t *to = const_cast<uint8_t *>(gWin) + buffer->at;
        bool copied = true;
        if (big) {
            // The client's pages are wired for the copy (the descriptor comes unprepared).
            copied = big->prepare() == kIOReturnSuccess;
            if (copied) {copied = big->readBytes(0, to, (IOByteCount)length) == length; big->complete();}
        } else memcpy(to, args->structureInput, (size_t)length);
        __asm__ volatile("dsb sy" ::: "memory");
        IOLockLock(gLock);
        IOReturn result = kIOReturnSuccess;
        if (session != s || !s->live || s->failed || !copied) {buffer->state = s->live ? BufHost : BufNone; result = copied ? kIOReturnDeviceError : kIOReturnVMError;}
        else if (!sendBuffer(*s, kPortBitstream, kHostIntr, *buffer, up(buffer->bytes, 256), (uint32_t)length, args->scalarInput[0], kNonSecure)) {
            buffer->state = BufHost; result = kIOReturnNoResources;
        } else {buffer->state = BufQueued; s->inPts[buffer->index] = args->scalarInput[0]; x910_iris_dec[4] = x910_iris_dec[4] + 1;}
        IOLockUnlock(gLock);
        return result;
    }
    IOReturn dequeue(IOExternalMethodArguments *args) {
        if (!args->structureOutput || args->structureOutputSize < sizeof(X910IrisFrame)) return kIOReturnBadArgument;
        X910IrisFrame frame = {};
        frame.status = 1;
        IOLockLock(gLock);
        Session *s = session;
        if (!s) {IOLockUnlock(gLock); return kIOReturnNotOpen;}
        int pick = -1;
        auto ready = [s, &pick] {
            pick = -1;
            for (uint32_t i = 0; i < s->outCount; ++i)
                if (s->out[i].state == BufReady && (pick < 0 || s->picture[i].seq < s->picture[pick].seq)) pick = (int)i;
            return pick >= 0 || s->failed || s->eos || s->dropCount;
        };
        waitFor(*s, (uint32_t)umin((uint32_t)args->scalarInput[0], 5000), ready);
        if (s->dropCount && !s->failed) {
            // Reported before any picture: the plug-in settles that frame's token at once.
            frame.status = 4; frame.pts = s->dropped[s->dropHead];
            s->dropHead = (s->dropHead + 1) % kDropped; --s->dropCount;
            pick = -1;
        } else if (pick >= 0) {
            const Picture &p = s->picture[pick];
            s->out[pick].state = BufClient;
            frame.status = 0; frame.index = (uint32_t)pick; frame.generation = s->generation; frame.offset = (uint32_t)pick * s->outBytes;
            frame.dataSize = p.size; frame.width = s->visibleW; frame.height = s->visibleH; frame.stride = s->ow; frame.scanlines = s->oh;
            frame.cropLeft = s->cropLeft; frame.cropTop = s->cropTop; frame.picture = p.picture; frame.flags = p.flags; frame.regionBytes = s->outRegion;
            frame.pts = p.pts;
        } else if (s->failed) {
            frame.status = 3; frame.failure = s->failure;
        } else if (s->eos) {
            // The drain is over and every picture is out: both ports go on (HFI_CMD_RESUME with the drain as its reason).
            frame.status = 2;
            if (s->inputPaused) sendU32(*s, kCmdResume, kPayloadU32, kPortBitstream, kCmdDrain, kRI);
            sendU32(*s, kCmdResume, kPayloadU32, kPortRaw, kCmdDrain, kRI);
            s->inputPaused = false; s->eos = false; s->draining = false;
            requeueHostOutputs(*s);
        }
        const uint32_t at = pick >= 0 ? s->out[pick].at : 0, bytes = pick >= 0 ? s->ow * s->oh * 3 / 2 : 0;
        IOLockUnlock(gLock);
        // The picture was written by the core, not through this CPU's caches: whatever they hold of that memory is dropped, so the
        // client's (cached) mapping reads the new bytes.
        if (bytes && native_ufs_iris_cva) cleanToPoc(native_ufs_iris_cva + at, bytes);
        memcpy(args->structureOutput, &frame, sizeof frame);
        args->structureOutputSize = sizeof frame;
        return kIOReturnSuccess;
    }
    IOReturn externalMethod(uint32_t selector, IOExternalMethodArguments *args, IOExternalMethodDispatch *, OSObject *, void *) override {
        if (!args || !gCore) return kIOReturnNotReady;
        switch (selector) {
        case 0: {
            if (args->scalarInputCount != 3 && args->scalarInputCount != 6) return kIOReturnBadArgument;
            const bool extra = args->scalarInputCount == 6;   // + property id, value, port: an experiment's extra property
            IOLockLock(gLock);
            IOReturn result = kIOReturnSuccess;
            if (session) result = kIOReturnExclusiveAccess;
            else if (!(session = sessionOpen((uint32_t)args->scalarInput[0], (uint32_t)args->scalarInput[1], (uint32_t)args->scalarInput[2],
                                             extra ? (uint32_t)args->scalarInput[3] : 0, extra ? (uint32_t)args->scalarInput[4] : 0,
                                             extra ? (uint32_t)args->scalarInput[5] : 0))) result = kIOReturnNoResources;
            else if (session->failed) {sessionClose(*session); session = nullptr; result = kIOReturnDeviceError;}
            IOLockUnlock(gLock);
            return result;
        }
        case 1: return args->scalarInputCount == 2 ? decode(args) : kIOReturnBadArgument;
        case 2: return args->scalarInputCount == 1 ? dequeue(args) : kIOReturnBadArgument;
        case 3: {
            if (args->scalarInputCount != 2) return kIOReturnBadArgument;
            IOLockLock(gLock);
            Session *s = session;
            const uint32_t index = (uint32_t)args->scalarInput[0];
            if (s && index < s->outCount && (uint32_t)args->scalarInput[1] == s->generation && s->out[index].state == BufClient) {
                s->out[index].state = BufHost;
                requeueHostOutputs(*s);
            }
            IOLockUnlock(gLock);
            return kIOReturnSuccess;
        }
        case 4: {
            IOLockLock(gLock);
            Session *s = session;
            IOReturn result = !s ? kIOReturnNotOpen : s->failed ? kIOReturnDeviceError : kIOReturnSuccess;
            if (s && !s->failed && !s->draining) {
                if (sendEntry(s->sid, kCmdDrain, kRIN, kPayloadNone, kPortBitstream, nullptr, 0)) s->draining = true;
                else result = kIOReturnNoResources;
            }
            IOLockUnlock(gLock);
            return result;
        }
        case 5: closeSession(); return kIOReturnSuccess;
        case 6: {
            if (!args->structureOutput || args->structureOutputSize < 64) return kIOReturnBadArgument;
            uint32_t snap[16];
            for (unsigned i = 0; i < 16; ++i) snap[i] = x910_iris_dec[i];
            memcpy(args->structureOutput, snap, 64);
            args->structureOutputSize = 64;
            return kIOReturnSuccess;
        }
        case 8: {
            if (args->scalarInputCount != 4) return kIOReturnBadArgument;
            const uint32_t index = (uint32_t)args->scalarInput[0], plane = (uint32_t)args->scalarInput[2], rowBytes = (uint32_t)args->scalarInput[3];
            IOLockLock(gLock);
            Session *s = session;
            const bool valid = s && index < s->outCount && (uint32_t)args->scalarInput[1] == s->generation && s->out[index].state == BufClient && plane < 2;
            const uint32_t at = valid ? s->out[index].at : 0, stride = valid ? s->ow : 0, width = valid ? s->visibleW : 0;
            const uint32_t rows = valid ? (plane ? s->visibleH / 2 : s->visibleH) : 0;
            const uint32_t from = valid ? (plane ? s->ow * s->oh + (s->cropTop / 2) * s->ow + (s->cropLeft & ~1u) : s->cropTop * s->ow + s->cropLeft) : 0;
            IOLockUnlock(gLock);
            if (!valid || !rows || !width || rowBytes < width || !native_ufs_iris_cva) return kIOReturnBadArgument;
            const uint64_t need = (uint64_t)(rows - 1) * rowBytes + width;
            const uint8_t *source = native_ufs_iris_cva + at + from;
            if (IOMemoryDescriptor *big = args->structureOutputDescriptor) {
                if (big->getLength() < need) return kIOReturnNoSpace;
                if (big->prepare() != kIOReturnSuccess) return kIOReturnVMError;
                bool ok = true;
                if (rowBytes == stride) ok = big->writeBytes(0, source, (IOByteCount)need) == need;
                else for (uint32_t row = 0; ok && row < rows; ++row) ok = big->writeBytes((IOByteCount)row * rowBytes, source + (size_t)row * stride, width) == width;
                big->complete();
                args->structureOutputDescriptorSize = (uint32_t)need;
                return ok ? kIOReturnSuccess : kIOReturnVMError;
            }
            if (!args->structureOutput || args->structureOutputSize < need) return kIOReturnNoSpace;
            for (uint32_t row = 0; row < rows; ++row) memcpy(static_cast<uint8_t *>(args->structureOutput) + (size_t)row * rowBytes, source + (size_t)row * stride, width);
            args->structureOutputSize = (uint32_t)need;
            return kIOReturnSuccess;
        }
        case 7: {
            if (!args->structureInput || !args->structureInputSize || args->structureInputSize > 160) return kIOReturnBadArgument;
            IOLockLock(gLock);
            const size_t cap = sizeof x910_iris_vt - 1, length = args->structureInputSize;
            size_t have = strnlen(x910_iris_vt, cap);
            if (have + length + 1 > cap) {
                const size_t drop = have + length + 1 - cap;
                memmove(x910_iris_vt, x910_iris_vt + drop, have - drop);
                have -= drop;
            }
            memcpy(x910_iris_vt + have, args->structureInput, length);
            for (size_t i = have; i < have + length; ++i) if (x910_iris_vt[i] < 32 || x910_iris_vt[i] == '|') x910_iris_vt[i] = ' ';
            x910_iris_vt[have + length] = '|';
            x910_iris_vt[have + length + 1] = 0;
            gPublishSoon = true;
            IOLockUnlock(gLock);
            return kIOReturnSuccess;
        }
        default: return kIOReturnUnsupported;
        }
    }
};
OSDefineMetaClassAndStructors(X910VideoDecoderUserClient, IOUserClient)

namespace {
// Level 4: the lock, the window's ranges, the interrupt and the service; then this thread serves the queues.
void decodeService() {
    gCore = static_cast<Core *>(IOMallocZeroData(sizeof(Core)));
    gLock = IOLockAlloc();
    if (!gCore || !gLock || native_ufs_iris_bytes <= kUcBytes) {x910_iris_dec[0] = (uint32_t)-1; return;}
    gCore->free[0] = {kUcBytes, native_ufs_iris_bytes - kUcBytes};
    gCore->freeCount = 1;
    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) {x910_iris_dec[0] = (uint32_t)-2; return;}
    x910_iris_static_init();
    if (OSMetaClass::postModLoad(handle)) {x910_iris_dec[0] = (uint32_t)-3; return;}
    // x910-iris-irq=1 attaches the core's interrupt (SPI 174); without it the 2 ms deadline alone serves the queues (iris2b: the
    // first decode with the interrupt attached froze the whole system; until that is understood the interrupt is opt-in).
    unsigned irq = 0;
    PE_parse_boot_argn("x910-iris-irq", &irq, sizeof irq);
    if (irq == 1 && armcpu_spi_attach) {
        int rc = 0;
        for (unsigned tries = 0; tries < 40; ++tries) {
            rc = armcpu_spi_attach(32 + 174, false, irisIrq, nullptr, nullptr, nullptr);
            if (rc != kIOReturnNotReady) break;
            IOSleep(250);
        }
        if (rc) x910_iris_dec[12] = (uint32_t)rc;   // no interrupt: the 2 ms deadline alone serves the queues
    }
    X910VideoDecoder *decoder = OSTypeAlloc(X910VideoDecoder);
    if (!decoder || !decoder->init() || !decoder->attach(IOService::getPlatform())) {
        if (decoder) decoder->release();
        x910_iris_dec[0] = (uint32_t)-4;
        return;
    }
    if (!decoder->start(IOService::getPlatform()) || !decoder->startDecoder()) {
        decoder->detach(IOService::getPlatform());
        decoder->release();
        x910_iris_dec[0] = (uint32_t)-5;
        return;
    }
    decoder->release();   // the platform's attachment keeps it
    x910_iris_dec[0] = 1;
    printf("x910-iris: decode service registered, window %u MiB\n", native_ufs_iris_bytes >> 20);
    coreLoop();
}

void irisThread(void *, wait_result_t) {
    unsigned delay = 135;
    PE_parse_boot_argn("x910-iris-delay", &delay, sizeof delay);
    x910_iris_stats[21] = (int32_t)native_ufs_iris_stream[0]; x910_iris_stats[22] = (int32_t)native_ufs_iris_stream[1];
    IOSleep(delay * 1000);
    if (!mapWindow(gIris, kIris, kIrisSize) || !mapWindow(gCc, kVideoCc, kVideoCcSize) || !mapWindow(gGcc, kGccVideo, 0x1000)) {
        fail(StMapped, -12);
        return;
    }
    stage(StMapped);
    const uint64_t began = mach_absolute_time();
    bool ok = powerOn();
    if (ok && gLevel >= 2) ok = loadFirmware() && boot();
    if (ok && gLevel >= 3) ok = hfiInit();
    uint64_t ns = 0;
    absolutetime_to_nanoseconds(mach_absolute_time() - began, &ns);
    x910_iris_stats[23] = (int32_t)(ns / 1000000);
    if (gBlob.data) {IOFreeData(gBlob.data, (vm_size_t)gBlob.size); gBlob.data = nullptr;}
    publish();
    if (ok && gLevel >= 4) decodeService();   // does not come back once the service is up
    // The firmware's later debug lines and messages keep showing for a while (stage 1 has no client yet).
    if (gLevel >= 2 && x910_iris_stats[0] >= StBooted)
        for (unsigned k = 0; k < 300; ++k) {IOSleep(200); if (service()) publish();}
    x910_iris_stats[14] = (int32_t)rd(gIris, kCtrlStatus);
    survey();
    publish();
}
}  // namespace

extern "C" void x910_iris_probe(void) {
    // use28: the decode service is on by default (level 4); x910-iris=0 turns the video core off, 1..3 stop at an earlier stage.
    if (!PE_parse_boot_argn("x910-iris", &gLevel, sizeof gLevel)) gLevel = 4;
    if (!gLevel || gLevel > 4 || x910_iris_stats[0]) return;
    thread_t thread;
    if (kernel_thread_start(irisThread, nullptr, &thread) == KERN_SUCCESS) thread_deallocate(thread);
}
