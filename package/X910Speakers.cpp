// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (amp1): the four CS35L45 speaker amplifiers, step one: find them on their bus. The owner's Ubuntu port (sources/ubuntu-x910-ref
// sm8550-samsung-gts9uwifi.dts) puts them on i2c_hub_6 (GENI SE6 of the I2C master hub at 0x998000, SDA GPIO 8 / SCL GPIO 9, function
// i2chub0_se6, 400 kHz) at 0x30 (rear left), 0x31 (front left), 0x32 (rear right), 0x33 (front right), with one shared reset line
// (GPIO 42, active high = out of reset) and one shared power switch (GPIO 19, "always on"). The amplifier's registers are 32 bits wide
// at 32-bit addresses: DEVID at 0x0 reads 0x0035A450, REVID at 0x4. Boot argument x910-amp:
//   1  read only: clock votes, the four pins, the engine's firmware and clock registers; DEVID when the engine already runs I2C
//   2  also vote the hub clocks (gcc-sm8550.c: S6 0x52008 bit 16, CORE bit 8, S_AHB bit 7) and set the engine's clock/timing (as the
//      battery driver does for SE8) when the I2C firmware runs without them
//   3  also drive the power switch high and pulse the reset line (low 2 ms, then high) before reading
// One kernel thread, 25 s after boot; each transfer is polled with the battery driver's 20 ms deadline. Nothing is written to the
// amplifiers. The row [amp] of storage/BootLog.c prints x910_amp_diag.
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>
extern "C" {
#include "GeniI2c.h"
}

// [0] stage (1 thread, 2 clocks on, 3 engine usable, 4 read done; negative: the failed step), [1] GCC 0x52008, [2] S6 CBCR 0x170ac,
// [3] CORE CBCR 0x23144, [4] S_AHB CBCR 0x23140, [5] S6 RCG CMD 0x170b0, [6] GPIO 8 cfg, [7] GPIO 9 cfg, [8] GPIO 19 cfg<<16|io,
// [9] GPIO 42 cfg<<16|io, [10] GENI_FW_REVISION, [11] GENI_CLK_CFG, [12..15] DEVID of 0x30..0x33 (-1: no answer).
extern "C" {volatile int32_t x910_amp_diag[16];}

namespace {
constexpr uint64_t kGcc = 0x100000, kTlmm = 0xf100000, kSe6 = 0x998000;
constexpr uint32_t kVote0 = 0x52008, kS6Cbcr = 0x170ac, kCoreCbcr = 0x23144, kAhbCbcr = 0x23140, kS6Rcg = 0x170b0;
constexpr uint32_t kS6Vote = 1u << 16, kCoreVote = 1u << 8, kAhbVote = 1u << 7, kClkOff = 1u << 31;
constexpr unsigned kSda = 8, kScl = 9, kPower = 19, kReset = 42;
constexpr uint8_t kAddresses[4] = {0x30, 0x31, 0x32, 0x33};

struct Window {IOMemoryMap *map; volatile uint32_t *va;};
bool mapWindow(Window &w, uint64_t base, uint64_t size) {
    IODeviceMemory *memory = IODeviceMemory::withRange(base, size);
    w.map = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache) : nullptr;
    if (memory) memory->release();
    w.va = w.map ? reinterpret_cast<volatile uint32_t *>(w.map->getVirtualAddress()) : nullptr;
    return w.va != nullptr;
}
void unmap(Window &w) {if (w.map) w.map->release(); w = {};}
uint32_t seRead(void *ctx, uint32_t reg) {return static_cast<volatile uint32_t *>(ctx)[reg / 4];}
void seWrite(void *ctx, uint32_t reg, uint32_t value) {static_cast<volatile uint32_t *>(ctx)[reg / 4] = value; __builtin_arm_dsb(0xf);}

GeniI2c gI2c;
int finish() {
    for (int i = 0; i < 200; ++i) {int r = geni_i2c_poll(&gI2c); if (r != GeniPending) return r; IODelay(100);}
    for (int step = 0; step < 3; ++step) {
        int r = geni_i2c_timeout(&gI2c);
        if (r != GeniPending) return r;
        for (int i = 0; i < 50; ++i) {r = geni_i2c_poll(&gI2c); if (r != GeniPending) return r; IODelay(100);}
    }
    return GeniFailed;
}
// A 32-bit register of one amplifier: 4 address bytes out (stop held), 4 data bytes back, both big-endian.
int64_t readReg(uint8_t address, uint32_t reg) {
    gI2c.address = address;
    const uint8_t bytes[4] = {uint8_t(reg >> 24), uint8_t(reg >> 16), uint8_t(reg >> 8), uint8_t(reg)};
    if (geni_i2c_start_read_bytes(&gI2c, bytes, 4, 4)) return -1;
    if (finish() != GeniDone) return -1;
    const uint32_t rx = gI2c.rx;   // first byte in bits 7:0
    return int64_t((rx & 0xff) << 24 | ((rx >> 8) & 0xff) << 16 | ((rx >> 16) & 0xff) << 8 | ((rx >> 24) & 0xff));
}

void ampThread(void *parameter, wait_result_t) {
    const unsigned level = unsigned(uintptr_t(parameter));
    thread_set_thread_name(current_thread(), "x910-amp");
    x910_amp_diag[0] = 1;
    IOSleep(25000);
    Window gcc = {}, tlmm = {}, se = {};
    if (!mapWindow(gcc, kGcc, 0x80000) || !mapWindow(tlmm, kTlmm, 0x100000)) {x910_amp_diag[0] = -1; unmap(gcc); unmap(tlmm); return;}
    auto g = [&](uint32_t offset) {return gcc.va[offset / 4];};
    auto pin = [&](unsigned n, unsigned reg) -> volatile uint32_t & {return tlmm.va[(n * 0x1000 + reg) / 4];};
    auto clocksOn = [&]() {return !(g(kS6Cbcr) & kClkOff) && !(g(kCoreCbcr) & kClkOff) && (!(g(kAhbCbcr) & kClkOff) || (g(kAhbCbcr) & 2u));};
    auto record = [&]() {
        x910_amp_diag[1] = int32_t(g(kVote0)); x910_amp_diag[2] = int32_t(g(kS6Cbcr)); x910_amp_diag[3] = int32_t(g(kCoreCbcr));
        x910_amp_diag[4] = int32_t(g(kAhbCbcr)); x910_amp_diag[5] = int32_t(g(kS6Rcg));
        x910_amp_diag[6] = int32_t(pin(kSda, 0)); x910_amp_diag[7] = int32_t(pin(kScl, 0));
        x910_amp_diag[8] = int32_t(pin(kPower, 0) << 16 | (pin(kPower, 4) & 0xffff)); x910_amp_diag[9] = int32_t(pin(kReset, 0) << 16 | (pin(kReset, 4) & 0xffff));
    };
    record();
    if (level >= 3) {
        // Power switch: output, high. Reset: output, low 2 ms, high (the Linux driver's probe sequence); 2 ms more before the first read.
        pin(kPower, 0) = (pin(kPower, 0) & ~0x3cu) | (1u << 9); pin(kPower, 4) = 2u; __builtin_arm_dsb(0xf);
        pin(kReset, 0) = (pin(kReset, 0) & ~0x3cu) | (1u << 9); pin(kReset, 4) = 0u; __builtin_arm_dsb(0xf);
        IOSleep(2);
        pin(kReset, 4) = 2u; __builtin_arm_dsb(0xf);
        IOSleep(2);
        record();
    }
    if (!clocksOn() && level >= 2) {
        gcc.va[kVote0 / 4] = g(kVote0) | kS6Vote | kCoreVote | kAhbVote;
        __builtin_arm_dsb(0xf);
        for (int i = 0; i < 100 && !clocksOn(); ++i) IODelay(10);
        record();
    }
    if (!clocksOn()) {x910_amp_diag[0] = -2; unmap(gcc); unmap(tlmm); return;}
    x910_amp_diag[0] = 2;
    if (!mapWindow(se, kSe6, 0x4000)) {x910_amp_diag[0] = -3; unmap(gcc); unmap(tlmm); return;}
    const GeniIo io = {seRead, seWrite, const_cast<uint32_t *>(se.va)};
    auto seRecord = [&]() {x910_amp_diag[10] = int32_t(seRead(io.ctx, GENI_FW_REVISION)); x910_amp_diag[11] = int32_t(seRead(io.ctx, GENI_CLK_CFG));};
    seRecord();
    uint32_t config = 0;
    if (geni_i2c_prepare(&gI2c, &io, kAddresses[0], &config)) {
        const bool i2cFirmware = ((seRead(io.ctx, GENI_FW_REVISION) >> 8) & 0xff) == GENI_PROTO_I2C;
        if (level < 2 || !i2cFirmware || (seRead(io.ctx, GENI_IF_DISABLE) & 1)) {x910_amp_diag[0] = -4; unmap(se); unmap(gcc); unmap(tlmm); return;}
        seWrite(io.ctx, 0x7c, 0);                              // SE_GENI_CLK_SEL: the 19.2 MHz source
        seWrite(io.ctx, GENI_CLK_CFG, (2u << 4) | 1u);         // divider 2, enabled
        seWrite(io.ctx, GENI_SCL_COUNTERS, (5u << 20) | (12u << 10) | 24u);   // 400 kHz
        seRecord();
        if (geni_i2c_prepare(&gI2c, &io, kAddresses[0], &config)) {x910_amp_diag[0] = -5; unmap(se); unmap(gcc); unmap(tlmm); return;}
    }
    x910_amp_diag[0] = 3;
    for (unsigned i = 0; i < 4; ++i) {
        const int64_t id = readReg(kAddresses[i], 0);
        x910_amp_diag[12 + i] = id < 0 ? -1 : int32_t(id);
    }
    x910_amp_diag[0] = 4;
    unmap(se); unmap(gcc); unmap(tlmm);
}
}  // namespace

extern "C" void x910_amp_probe(void) {
    unsigned level = 0;
    if (!PE_parse_boot_argn("x910-amp", &level, sizeof level) || !level || level > 3 || x910_amp_diag[0]) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(ampThread, reinterpret_cast<void *>(uintptr_t(level)), &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else x910_amp_diag[0] = -10;
}
