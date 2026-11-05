// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (dsi1): a read-only look at the DSI controller the UEFI left driving the ANA38407 panel (dsi0 at 0xae94000, command mode, single
// link), for the brightness service to come (DCS 0x51 over the command DMA, as msm's dsi_host.c sends it). Boot argument x910-dsi=1.
// DSI 6G: the hardware version is at offset 0 and every other register sits 4 bytes after its documented offset (dsi_cfg.h
// DSI_6G_REG_SHIFT). Read once, 150 s after boot, while the render server keeps the link running.
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IODeviceMemory.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>

// [0] stage (1 mapped, 2 read; negative: the step that failed), [1] hardware version, then CTRL, STATUS0, FIFO_STATUS, CMD_DMA_CTRL,
// CMD_CFG1, DMA_BASE, DMA_LEN, CMD_MODE_MDP_STREAM0_CTRL, TRIG_CTRL, LANE_CTRL, EOT_PACKET_CTRL, ERR_INT_MASK0, INTR_CTRL, CLK_CTRL,
// CLK_STATUS, CMD_MODE_MDP_CTRL2 at [2..17]; [18] INTR_CTRL again one second later, [19] STATUS0 one second later.
extern "C" {volatile uint32_t native_dsi_stats[20];}

namespace {
constexpr uint64_t kDsi0 = 0xae94000, kDsiBytes = 0x400;
constexpr uint32_t kShift = 4;
constexpr uint32_t kRegs[16] = {0x000, 0x004, 0x008, 0x038, 0x040, 0x044, 0x048, 0x054, 0x080, 0x0a8, 0x0c8, 0x108, 0x10c, 0x118, 0x11c, 0x1b4};

void dsiThread(void *, wait_result_t) {
    thread_set_thread_name(current_thread(), "x910-dsi");
    IOSleep(150000);
    IODeviceMemory *memory = IODeviceMemory::withRange(kDsi0, kDsiBytes);
    IOMemoryMap *map = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache) : nullptr;
    if (memory) memory->release();
    if (!map) {native_dsi_stats[0] = uint32_t(-1); return;}
    volatile uint32_t *dsi = reinterpret_cast<volatile uint32_t *>(map->getVirtualAddress());
    native_dsi_stats[0] = 1;
    native_dsi_stats[1] = dsi[0];
    for (unsigned i = 0; i < 16; ++i) native_dsi_stats[2 + i] = dsi[(kShift + kRegs[i]) / 4];
    IOSleep(1000);
    native_dsi_stats[18] = dsi[(kShift + 0x10c) / 4];
    native_dsi_stats[19] = dsi[(kShift + 0x004) / 4];
    native_dsi_stats[0] = 2;
}
}  // namespace

extern "C" void x910_dsi_probe(void) {
    unsigned enabled = 0;
    if (!PE_parse_boot_argn("x910-dsi", &enabled, sizeof enabled) || enabled != 1 || native_dsi_stats[0]) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(dsiThread, nullptr, &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else native_dsi_stats[0] = uint32_t(-7);
}
