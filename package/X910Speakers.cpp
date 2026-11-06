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
//   4  (amp2) also run the Linux driver's initialisation on every amplifier that answered: OTP boot wait, errata patch, the board's
//      GPIO/SDOUT properties, I2S consumer format, PLL on BCLK 1.536 MHz, 48 kHz / 16-bit, analog gain 16 dBV and digital 0 dB (x910-amp-gain / x910-amp-vol; vol1: files3 sounded very quiet at
//      maximum with 10 dBV and -30 dB, 39 dB under the Linux default), and
//      the left/right DAC source (0x30/0x31 ASP_RX1, 0x32/0x33 ASP_RX2); GLOBAL_EN stays off, so nothing can sound yet. Register
//      addresses/values are mainline sound/soc/codecs/cs35l45.c and cs35l45-tables.c (fetched 2026-11-06; the X910 amp research in
//      artifacts/audio-research-20261106/research-cs35l45.md records the line numbers). I2C writes are 4 address + 4 data bytes, MSB first.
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
// amp2: per amplifier (0x30..0x33): [0..3] init result (0 ok, else -(1 + step index)), [4..7] REVID, [8..11] IRQ1_EINT_1 after init,
// [12..15] REFCLK_INPUT read back (expected 0x370).
extern "C" {volatile int32_t x910_amp2_diag[16];}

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
[[maybe_unused]] void unmap(Window &w) {if (w.map) w.map->release(); w = {};}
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


int writeReg(uint8_t address, uint32_t reg, uint32_t value) {
    gI2c.address = address;
    const uint8_t bytes[8] = {uint8_t(reg >> 24), uint8_t(reg >> 16), uint8_t(reg >> 8), uint8_t(reg),
                              uint8_t(value >> 24), uint8_t(value >> 16), uint8_t(value >> 8), uint8_t(value)};
    if (geni_i2c_start_write_bytes(&gI2c, bytes, 8)) return -1;
    return finish() == GeniDone ? 0 : -1;
}
enum StepOp : uint8_t {OpWrite, OpUpdate, OpRead, OpDelay, OpPoll};
struct Step {StepOp op; uint32_t reg, mask, value;};
#define W(r, v) {OpWrite, (r), 0, (v)}
#define U(r, m, v) {OpUpdate, (r), (m), (v)}
#define R(r) {OpRead, (r), 0, 0}
#define D(ms) {OpDelay, 0, 0, (ms)}
#define P(r, m, ms) {OpPoll, (r), (m), (ms)}
// cs35l45.c probe (1440-1489), errata patch (cs35l45-tables.c:14-34), DTS properties (1242-1300), set_fmt (690-746), set_pll (663-688,
// freq code 0x1B = 1.536 MHz), hw_params (748-819), then the quiet level. GLOBAL_ENABLES (0x2014) is never touched here.
const Step kInit[] = {
    P(0x0000E01C, 0x00000002, 5),                              // IRQ1_EINT_4.OTP_BOOT_DONE_STS
    R(0x00000004),                                             // REVID (kept in x910_amp2_diag)
    W(0x0000E01C, 0x00000003),                                 // ack OTP_BOOT_DONE | OTP_BUSY
    W(0x00000040, 0x00000055), W(0x00000040, 0x000000AA),      // TEST_KEY unlock
    W(0x00000044, 0x00000055), W(0x00000044, 0x000000AA),      // USER_KEY unlock
    W(0x00006480, 0x0830500A), W(0x00007C60, 0x1000850B), W(0x0000382C, 0x007000D0), W(0x00006404, 0x0001B636),
    W(0x00002C08, 0x00000009), W(0x00006850, 0x0A30FFC4), W(0x00003820, 0x00040100), W(0x00003824, 0x00000000),
    W(0x00007CFC, 0x62870004), W(0x00007C60, 0x1001850B),
    W(0x00000040, 0x00000000), W(0x00000044, 0x00000000),      // lock
    W(0x00003808, 0xF0000003), W(0x0000380C, 0x08710220), W(0x00002034, 0x00200000),
    U(0x00002430, 0x00700000, 0x00200000),                     // SYNC_GPIO1.GPIO_CTRL = 2 (cirrus,gpio-ctrl1)
    U(0x00002434, 0x00700000, 0x00200000),                     // INTB_GPIO2_MCLK_REF.GPIO_CTRL = 2 (cirrus,gpio-ctrl2)
    U(0x0000480C, 0x00000003, 0x00000003),                     // ASP_CONTROL3: SDOUT high-Z (the four amps share the line)
    U(0x00004808, 0x00000744, 0x00000200),                     // ASP_CONTROL2: I2S, no inversion
    W(0x00002C04, 0x00000D10), W(0x00002C04, 0x00000B70),      // REFCLK_INPUT: open loop, freq 0x1B, BCLK
    W(0x00002C04, 0x00000B60), W(0x00002C04, 0x00000360), W(0x00002C04, 0x00000370),
    U(0x00002C0C, 0x0000001F, 0x00000003),                     // GLOBAL_SAMPLE_RATE 48 kHz
    W(0x00004808, 0x10180200),                                 // ASP_WIDTH_RX 16
    W(0x00004840, 0x00000010),                                 // ASP_DATA_CONTROL5.ASP_WL 16
    W(0x00007800, 0x00002200),                                 // AMP_GAIN 16 dBV (reset 0x2300 = 19 dBV; x910-amp-gain)
    W(0x00007000, 0x00100000),                                 // AMP_VOL_PCM 0 dB (reset value; x910-amp-vol)
    R(0x00002C04),                                             // read back (kept)
    R(0x0000E010),                                             // IRQ1_EINT_1 (kept)
};
// Runs the steps on one amplifier; returns 0 or -(1 + index of the failed step). Reads land in reads[] in order.
int runSteps(uint8_t address, const Step *steps, unsigned count, int64_t *reads, unsigned readCap) {
    unsigned r = 0;
    for (unsigned i = 0; i < count; ++i) {
        const Step &s = steps[i];
        switch (s.op) {
        case OpWrite: if (writeReg(address, s.reg, s.value)) return -int(1 + i); break;
        case OpUpdate: {
            const int64_t v = readReg(address, s.reg);
            if (v < 0 || writeReg(address, s.reg, (uint32_t(v) & ~s.mask) | (s.value & s.mask))) return -int(1 + i);
            break;
        }
        case OpRead: {
            const int64_t v = readReg(address, s.reg);
            if (v < 0) return -int(1 + i);
            if (reads && r < readCap) reads[r++] = v;
            break;
        }
        case OpDelay: IOSleep(s.value); break;
        case OpPoll: {
            bool ok = false;
            for (unsigned ms = 0; ms <= s.value && !ok; ++ms) {const int64_t v = readReg(address, s.reg); ok = v >= 0 && (uint32_t(v) & s.mask); if (!ok) IOSleep(1);}
            if (!ok) return -int(1 + i);
            break;
        }
        }
    }
    return 0;
}

// The whole bring-up at a given level (see the header), used by the probe thread and by the audio service (AudioProbe.cpp through
// x910_speakers_setup). The windows stay mapped for the power and status calls. Returns the stage reached (x910_amp_diag[0]).
Window gGcc, gTlmm, gSe;
int bringUp(unsigned level) {
    if (!gGcc.va && !mapWindow(gGcc, kGcc, 0x80000)) {x910_amp_diag[0] = -1; return -1;}
    if (!gTlmm.va && !mapWindow(gTlmm, kTlmm, 0x100000)) {x910_amp_diag[0] = -1; return -1;}
    Window &gcc = gGcc, &tlmm = gTlmm;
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
    if (level >= 2) {
        // amp1 (r29) found both I2C pins in plain GPIO mode (cfg 0x1: function 0, pull-down): the bus never moved. pinctrl-sm8550.c
        // PINGROUP(8/9, i2chub0_se6, ...) = function 1; pull-up, 8 mA as Samsung's DTS (drive-strength 8): cfg = 1<<2 | 3<<6 | 3.
        pin(kSda, 0) = (pin(kSda, 0) & ~0x1ffu) | (1u << 2) | (3u << 6) | 3u;
        pin(kScl, 0) = (pin(kScl, 0) & ~0x1ffu) | (1u << 2) | (3u << 6) | 3u;
        __builtin_arm_dsb(0xf);
    }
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
    if (!clocksOn()) {x910_amp_diag[0] = -2; return -2;}
    x910_amp_diag[0] = 2;
    if (!gSe.va && !mapWindow(gSe, kSe6, 0x4000)) {x910_amp_diag[0] = -3; return -3;}
    const GeniIo io = {seRead, seWrite, const_cast<uint32_t *>(gSe.va)};
    auto seRecord = [&]() {x910_amp_diag[10] = int32_t(seRead(io.ctx, GENI_FW_REVISION)); x910_amp_diag[11] = int32_t(seRead(io.ctx, GENI_CLK_CFG));};
    seRecord();
    uint32_t config = 0;
    if (geni_i2c_prepare(&gI2c, &io, kAddresses[0], &config)) {
        const bool i2cFirmware = ((seRead(io.ctx, GENI_FW_REVISION) >> 8) & 0xff) == GENI_PROTO_I2C;
        if (level < 2 || !i2cFirmware || (seRead(io.ctx, GENI_IF_DISABLE) & 1)) {x910_amp_diag[0] = -4; return -4;}
        seWrite(io.ctx, 0x7c, 0);                              // SE_GENI_CLK_SEL: the 19.2 MHz source
        seWrite(io.ctx, GENI_CLK_CFG, (2u << 4) | 1u);         // divider 2, enabled
        seWrite(io.ctx, GENI_SCL_COUNTERS, (5u << 20) | (12u << 10) | 24u);   // 400 kHz
        seRecord();
        if (geni_i2c_prepare(&gI2c, &io, kAddresses[0], &config)) {x910_amp_diag[0] = -5; return -5;}
    }
    x910_amp_diag[0] = 3;
    for (unsigned i = 0; i < 4; ++i) {
        const int64_t id = readReg(kAddresses[i], 0);
        x910_amp_diag[12 + i] = id < 0 ? -1 : int32_t(id);
    }
    x910_amp_diag[0] = 4;
    if (level >= 4) {
        // vol1: 0.125 dB steps, two's complement in bits 10:0, default 0 dB, capped at +2.75 dB (22 = Ubuntu's ALSA 420 on this
        // tablet: there is no speaker protection here) and floored at Linux's -102.25 dB. AMP_GAIN bits 9:8: 0=10, 1=13, 2=16, 3=19 dBV.
        uint32_t volume = 0;
        PE_parse_boot_argn("x910-amp-vol", &volume, sizeof volume);
        int32_t steps = int32_t(volume << 21) >> 21;
        if (steps > 22) steps = 22;
        if (steps < -818) steps = -818;
        volume = uint32_t(steps) & 0x7ff;
        uint32_t gain = 2;
        PE_parse_boot_argn("x910-amp-gain", &gain, sizeof gain);
        if (gain > 3) gain = 3;
        for (unsigned i = 0; i < 4; ++i) {
            if ((uint32_t)x910_amp_diag[12 + i] != 0x0035A450u && (uint32_t)x910_amp_diag[12 + i] != 0x0035A460u) {x910_amp2_diag[i] = -99; continue;}
            int64_t reads[4] = {-1, -1, -1, -1};
            int rc = runSteps(kAddresses[i], kInit, sizeof kInit / sizeof kInit[0], reads, 4);
            if (!rc) rc = writeReg(kAddresses[i], 0x00004C00, i < 2 ? 0x00000008 : 0x00000009) ? -98 : 0;   // DACPCM1_INPUT: left RX1, right RX2
            if (!rc && volume != 0) rc = writeReg(kAddresses[i], 0x00007000, 0x00100000 | volume) ? -97 : 0;
            if (!rc && gain != 2) rc = writeReg(kAddresses[i], 0x00007800, 0x00002000 | (gain << 8)) ? -96 : 0;
            x910_amp2_diag[i] = rc; x910_amp2_diag[4 + i] = int32_t(reads[0]); x910_amp2_diag[12 + i] = int32_t(reads[1]); x910_amp2_diag[8 + i] = int32_t(reads[2]);
        }
        x910_amp_diag[0] = 5;
    }
    return x910_amp_diag[0];
}
IOLock *gBusLock;
void ampThread(void *parameter, wait_result_t) {
    const unsigned level = unsigned(uintptr_t(parameter));
    thread_set_thread_name(current_thread(), "x910-amp");
    x910_amp_diag[0] = 1;
    IOSleep(25000);
    IOLockLock(gBusLock); bringUp(level); IOLockUnlock(gBusLock);
}
}  // namespace

extern "C" void x910_amp_probe(void) {
    unsigned level = 0, audio = 0;
    if (!gBusLock) gBusLock = IOLockAlloc();
    // With the audio service (sheng-audio) the amplifiers belong to AudioProbe.cpp, which calls x910_speakers_setup itself.
    if (PE_parse_boot_argn("sheng-audio", &audio, sizeof audio) && audio) return;
    if (PE_parse_boot_argn("x910-audio", &audio, sizeof audio) && audio == 1) return;   // use1: the audio service owns them too
    if (!PE_parse_boot_argn("x910-amp", &level, sizeof level) || !level || level > 4 || x910_amp_diag[0]) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(ampThread, reinterpret_cast<void *>(uintptr_t(level)), &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else x910_amp_diag[0] = -10;
}

// The audio service's interface (AudioProbe.cpp, X910): full bring-up (level 4), then per-start power up / per-stop power down and the
// status read. Masks are bits 0..3 for 0x30..0x33.
namespace {
// Linux DAPM order (cs35l45.c:99-107, 464, 488-489, soc-dapm.c up/down sequences): GLOBAL_EN, 5 ms, ASP_EN, RX_EN, HPF check / RX off,
// 3 ms, GLOBAL_EN off, ASP_EN off.
const Step kPowerUpLeft[] = {W(0x00002014, 0x00000001), D(5), U(0x0000201C, 0x08000000, 0x08000000), U(0x00004800, 0x00030000, 0x00010000),
                             R(0x00007004)};
const Step kPowerUpRight[] = {W(0x00002014, 0x00000001), D(5), U(0x0000201C, 0x08000000, 0x08000000), U(0x00004800, 0x00030000, 0x00020000),
                              R(0x00007004)};
const Step kHpfFix[] = {W(0x00000040, 0x55), W(0x00000040, 0xAA), W(0x00000044, 0x55), W(0x00000044, 0xAA), W(0x00007004, 0x00000000),
                        W(0x00000040, 0x00), W(0x00000044, 0x00)};
const Step kPowerDown[] = {U(0x00004800, 0x00030000, 0x00000000), D(3), W(0x00002014, 0x00000000), U(0x0000201C, 0x08000000, 0x00000000)};
const Step kStatus[] = {R(0x0000E010), R(0x0000E018), W(0x0000E010, 0xFFFFFFFF), W(0x0000E018, 0xFFFFFFFF)};
uint32_t gReady;
}
extern "C" int x910_speakers_setup(void) {
    if (!gBusLock) gBusLock = IOLockAlloc();
    if (!gBusLock) return -1;
    IOLockLock(gBusLock);
    x910_amp_diag[0] = 1;
    const int stage = bringUp(4);
    gReady = 0;
    if (stage >= 5) for (unsigned i = 0; i < 4; ++i) if (!x910_amp2_diag[i]) gReady |= 1u << i;
    IOLockUnlock(gBusLock);
    return stage >= 5 ? int(gReady) : stage < 0 ? stage : -6;
}
extern "C" void x910_speakers_power(int up) {
    if (!gBusLock) return;
    IOLockLock(gBusLock);
    for (unsigned i = 0; i < 4; ++i) {
        if (!(gReady & (1u << i))) continue;
        if (up) {
            int64_t reads[2] = {-1, -1};
            const Step *steps = i < 2 ? kPowerUpLeft : kPowerUpRight;
            runSteps(kAddresses[i], steps, 5, reads, 2);
            if (reads[0] > 0) runSteps(kAddresses[i], kHpfFix, sizeof kHpfFix / sizeof kHpfFix[0], nullptr, 0);
        } else runSteps(kAddresses[i], kPowerDown, sizeof kPowerDown / sizeof kPowerDown[0], nullptr, 0);
    }
    IOLockUnlock(gBusLock);
}
// EINT_3 bit 1 PLL lock, EINT_1 errors (bits 7, 8, 17, 29, 31 = 0xA0020180); both write-1-to-clear afterwards.
extern "C" void x910_speakers_status(int32_t *locked, int32_t *errors, int32_t raw[8]) {
    *locked = 0; *errors = 0;
    if (!gBusLock) return;
    IOLockLock(gBusLock);
    for (unsigned i = 0; i < 4; ++i) {
        if (!(gReady & (1u << i))) continue;
        int64_t reads[2] = {-1, -1};
        if (runSteps(kAddresses[i], kStatus, sizeof kStatus / sizeof kStatus[0], reads, 2)) continue;
        if (raw) {raw[2 * i] = int32_t(reads[0]); raw[2 * i + 1] = int32_t(reads[1]);}
        if (reads[1] & 2) *locked |= 1 << i;
        if (reads[0] & 0xA0020180) *errors |= 1 << i;
    }
    IOLockUnlock(gBusLock);
}
