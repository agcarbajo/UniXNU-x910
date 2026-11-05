// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (ddr1): a memory bandwidth vote for the application processor, as Android's interconnect driver keeps one under load and as
// HackiOS measured it (+20 % write bandwidth with all cores, fewer long frames): the DDR (MC0) and system cache (SH0) bus clock
// managers of the AOP command database get an active-only RPMh request of avg = peak = <vote> (14-bit BCM units, 0x3fff the
// maximum), and ACV the APPS vote (0, 8), through TCS 0 of the apps RSC DRV2, exactly as WifiProbe sends its rail requests. Boot
// argument x910-ddr-vote=N (1..16383). Read-only until the request; nothing else is touched.
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IODeviceMemory.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>
#include "QcomRpmh.h"

// [0] stage (1 db read, 2 resources found, 3 request sent, 4 done; negative: the step that failed), [1] MC0 address, [2] SH0 address,
// [3] ACV address, [4] the vote, [5] the TCS status register after the request, [6] the DRV id, [7] IRQ status after.
extern "C" {volatile uint32_t native_ddr_stats[8];}

namespace {
constexpr uint64_t kRscDrv = 0x17a20000, kRscTcs = 0xd00, kCmdDb = 0x81c60000, kCmdDbSize = 0x20000;
constexpr uint32_t kBcmCommit = 1u << 30, kBcmValid = 1u << 29;
uint32_t bcmVote(uint32_t avg, uint32_t peak) {return kBcmCommit | kBcmValid | (avg & 0x3fff) << 14 | (peak & 0x3fff);}
unsigned gVote;

struct Window {IOMemoryMap *map; volatile uint32_t *va;};
bool mapWindow(Window &w, uint64_t base, uint64_t size) {
    IODeviceMemory *memory = IODeviceMemory::withRange(base, size);
    w.map = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache) : nullptr;
    if (memory) memory->release();
    w.va = w.map ? reinterpret_cast<volatile uint32_t *>(w.map->getVirtualAddress()) : nullptr;
    return w.va != nullptr;
}
void release(Window &w) {if (w.map) w.map->release(); w.map = nullptr; w.va = nullptr;}

void ddrThread(void *, wait_result_t) {
    thread_set_thread_name(current_thread(), "x910-ddr");
    IOSleep(20000);   // after the WiFi probe's own requests on the same TCS
    uint8_t *db = static_cast<uint8_t *>(IOMalloc(kCmdDbSize));
    if (!db) {native_ddr_stats[0] = uint32_t(-1); return;}
    Window dbw = {}, rsc = {};
    if (!mapWindow(dbw, kCmdDb, kCmdDbSize)) {native_ddr_stats[0] = uint32_t(-2); IOFree(db, kCmdDbSize); return;}
    for (uint64_t i = 0; i < kCmdDbSize; i += 4) {const uint32_t w = dbw.va[i / 4]; memcpy(db + i, &w, 4);}
    release(dbw);
    native_ddr_stats[0] = 1;
    QcomRpmhResource mc0, sh0, acv;
    if (qcom_cmd_db_find(db, kCmdDbSize, "MC0", &mc0) || qcom_cmd_db_find(db, kCmdDbSize, "SH0", &sh0) ||
        qcom_cmd_db_find(db, kCmdDbSize, "ACV", &acv)) {native_ddr_stats[0] = uint32_t(-3); IOFree(db, kCmdDbSize); return;}
    IOFree(db, kCmdDbSize);
    native_ddr_stats[1] = mc0.address; native_ddr_stats[2] = sh0.address; native_ddr_stats[3] = acv.address;
    native_ddr_stats[4] = gVote;
    native_ddr_stats[0] = 2;
    if (!mapWindow(rsc, kRscDrv, 0x10000)) {native_ddr_stats[0] = uint32_t(-4); return;}
    volatile uint32_t *r = rsc.va;
    native_ddr_stats[6] = r[0];
    const QcomRscLayout layout = qcom_rsc_layout(r[0]);
    const unsigned tcs = 0;
    r[kRscTcs / 4] = 7u;
    __asm__ volatile("dsb sy" ::: "memory");
    // ddr2: ddr1 (all three commands at once, 0x3fff) stalled the board at ~90 s. x910-ddr-step=1 stops here (database and TCS state
    // only), 2 votes MC0 alone, 3 MC0 and SH0, 4 (default) adds ACV.
    unsigned step = 4;
    PE_parse_boot_argn("x910-ddr-step", &step, sizeof step);
    native_ddr_stats[5] = r[(kRscTcs + layout.status + tcs * layout.tcs_stride) / 4];
    native_ddr_stats[7] = r[(kRscTcs + layout.irq_status) / 4];
    if (step < 2) {native_ddr_stats[0] = 10; return;}
    const uint32_t addresses[3] = {mc0.address, sh0.address, acv.address};
    const uint32_t values[3] = {bcmVote(gVote, gVote), bcmVote(gVote, gVote), bcmVote(0, 8)};
    const unsigned count = step >= 4 ? 3 : step == 3 ? 2 : 1;
    QcomRpmhWrite writes[16];
    const unsigned n = qcom_rpmh_active_request(&layout, tcs, addresses, values, count, writes, 16);
    for (unsigned i = 0; i < n; ++i) r[(kRscTcs + writes[i].offset) / 4] = writes[i].value;
    __asm__ volatile("dsb sy" ::: "memory");
    native_ddr_stats[0] = 3;
    IOSleep(2);
    native_ddr_stats[5] = r[(kRscTcs + layout.status + tcs * layout.tcs_stride) / 4];
    native_ddr_stats[7] = r[(kRscTcs + layout.irq_status) / 4];
    const unsigned m = qcom_rpmh_finish(&layout, tcs, writes, 16);
    for (unsigned i = 0; i < m; ++i) r[(kRscTcs + writes[i].offset) / 4] = writes[i].value;
    __asm__ volatile("dsb sy" ::: "memory");
    native_ddr_stats[0] = 4;
}
}  // namespace

extern "C" void x910_ddr_vote_probe(void) {
    unsigned vote = 0;
    if (!PE_parse_boot_argn("x910-ddr-vote", &vote, sizeof vote) || !vote || vote > 0x3fff || native_ddr_stats[0]) return;
    gVote = vote;
    thread_t thread = nullptr;
    if (kernel_thread_start(ddrThread, nullptr, &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else native_ddr_stats[0] = uint32_t(-7);
}
