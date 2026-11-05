// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 battery (boot argument x910-battery): the Silicon Mitus SM5714 fuel gauge read from the AP over the I2C master hub, published as
// the IOPMPowerSource powerd reads (status bar, lock screen charging state, Settings > Battery).
//
// SM8550 boards normally take the battery from the ADSP battery manager (sheng: ShengBattery.cpp over PMIC GLINK), but Samsung's ADSP
// firmware has no charger_pd domain; the owner's Ubuntu port (sources/ubuntu-x910-ref, sm8550-samsung-gts9uwifi.dts, sm5714_battery.c)
// drives the SM5714 on i2c_hub_8 instead: GENI SE8 at 0x9a0000, SDA/SCL GPIO 206/207, charger 0x49, fuel gauge 0x71 (16-bit registers,
// values behind an SRAM read window). Register layout and conversions are those of sm5714_battery.c. Nothing is written to the charger:
// charging stays the chip's own (the bootloader's limits); the only fuel gauge write is the SRAM read address.
//
//  x910-battery=1  read the GCC clock votes/branches, the TLMM pins and, only when the SE's clocks run, its GENI registers; when the
//                  engine already runs the I2C firmware with its clock and timing set, read the gauge and publish the battery.
//  x910-battery=2  also vote the three I2C hub clocks (gcc-sm8550.c: S8 0x52010 bit 14, CORE 0x52008 bit 8, S_AHB 0x52008 bit 7) when off.
//  x910-battery=3  also set the SE clock and SCL timing for 400 kHz from 19.2 MHz (geni-i2c.c: divider 2, t_high 5, t_low 12, cycle 24)
//                  when the I2C firmware runs without them.
// Everything runs on its own kernel thread; a transfer is polled with a 20 ms deadline (GeniI2c.c cancel/abort on timeout).
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOPlatformExpert.h>
#include <IOKit/pwr_mgt/IOPM.h>
#include <IOKit/pwr_mgt/IOPMPowerSource.h>
#include <libkern/OSKextLib.h>
#include <libkern/c++/OSBoolean.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSNumber.h>
#include <libkern/c++/OSSymbol.h>
#include <mach/kmod.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>
extern "C" {
#include "GeniI2c.h"
}

extern kmod_info_t g_kernel_kmod_info;
extern "C" void x910_battery_static_init(void) __asm__("__GLOBAL__sub_I_X910Battery.cpp");

// The rows storage/BootLog.c prints: [battery] (same meaning as ShengBattery.cpp: [0] stage, 4 published, negative failed step;
// [1] percent, [2] mV, [3] mA (discharge negative), [4] temperature (0.1 C, gauge die), [5] flags (bit 0 present, 1 external, 2 charging,
// 3 full), [6] refreshes, [7] transfers done, [8] timeouts | failures << 16) and [x910-batt], this file's own diagnosis:
// [0] stage (1 thread, 2 clocks on, 3 engine usable, 4 gauge answered, 5 published; negative: the step that failed), [1] GCC 0x52008,
// [2] GCC 0x52010, [3] S8 CBCR 0x170e4, [4] CORE CBCR 0x23144, [5] S_AHB CBCR 0x23140, [6] S8 RCG CMD 0x170e8, [7] TLMM 206 config,
// [8] TLMM 207 config, [9] SE FW revision, [10] SE M_CLK_CFG, [11] SE SCL counters, [12] SE IF_DISABLE, [13] gauge id, [14] charger id
// (0x50), [15] charger status1 | status2 << 8, last GENI error status << 16.
extern "C" {
volatile int32_t native_battery_stats[16];
volatile int32_t x910_battery_diag[16];
}

namespace {
constexpr uint64_t kGcc = 0x100000, kTlmmPins = 0xf1ce000, kSe8 = 0x9a0000;
constexpr uint32_t kVote0 = 0x52008, kVote2 = 0x52010, kS8Cbcr = 0x170e4, kCoreCbcr = 0x23144, kAhbCbcr = 0x23140, kS8Rcg = 0x170e8;
constexpr uint32_t kS8Vote = 1u << 14, kCoreVote = 1u << 8, kAhbVote = 1u << 7, kClkOff = 1u << 31;
constexpr uint8_t kCharger = 0x49, kGauge = 0x71;
constexpr uint8_t kChgStatus1 = 0x0d, kChgStatus2 = 0x0e, kChgDeviceId = 0x50;
constexpr uint8_t kFgDeviceId = 0x00, kFgSramAddr = 0x8c, kFgSramData = 0x8d;
constexpr uint8_t kSramSoc = 0x00, kSramTemp = 0x07, kSramVbatAvg = 0x08, kSramCurrentAvg = 0x09;   // also VBAT 0x03, CURRENT 0x05
constexpr uint32_t kRefreshSeconds = 20, kDesignMah = 9800;   // EB-BX916ABY, Samsung's battery_full_capacity (Ubuntu DTS)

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
uint32_t gTimeouts, gFailures;

// Runs the started transfer to its end: 20 ms of polling, then the cancel/abort steps with 5 ms each.
int finish() {
    for (int i = 0; i < 200; ++i) {int r = geni_i2c_poll(&gI2c); if (r != GeniPending) return r; IODelay(100);}
    ++gTimeouts;
    for (int step = 0; step < 3; ++step) {
        int r = geni_i2c_timeout(&gI2c);
        if (r != GeniPending) return r;
        for (int i = 0; i < 50; ++i) {r = geni_i2c_poll(&gI2c); if (r != GeniPending) return r; IODelay(100);}
    }
    return GeniFailed;
}
bool fail(int r) {if (r == GeniDone) return false; ++gFailures; x910_battery_diag[15] = (x910_battery_diag[15] & 0xffff) | int32_t(gI2c.error_status << 16); return true;}
// 8-bit register of the charger block
int readByte(uint8_t address, uint8_t reg) {
    gI2c.address = address;
    if (geni_i2c_start_read(&gI2c, reg)) return -1;
    return fail(finish()) ? -1 : gI2c.data;
}
// 16-bit register of the fuel gauge (SMBus word: low byte first)
int readWord(uint8_t address, uint8_t reg) {
    gI2c.address = address;
    if (geni_i2c_start_read_bytes(&gI2c, &reg, 1, 2)) return -1;
    return fail(finish()) ? -1 : int(gI2c.rx & 0xffff);
}
int writeWord(uint8_t address, uint8_t reg, uint16_t value) {
    gI2c.address = address;
    const uint8_t bytes[3] = {reg, uint8_t(value), uint8_t(value >> 8)};
    if (geni_i2c_start_write_bytes(&gI2c, bytes, 3)) return -1;
    return fail(finish()) ? -1 : 0;
}
int readSram(uint8_t word) {return writeWord(kGauge, kFgSramAddr, word) ? -1 : readWord(kGauge, kFgSramData);}

// sm5714_battery.c conversions
int socPermille(int raw) {return (raw * 10) >> 8;}                       // unsigned Q8.8 percent
int millivolts(int raw) {return raw & 0x8000 ? 2700 - ((raw & 0x7fff) * 10) / 109 : (raw * 10) / 109 + 2700;}
int milliamps(int raw) {int ma = ((raw & 0x7fff) * 1000) / 2044; return raw & 0x8000 ? -ma : ma;}   // discharge negative
int decicelsius(int raw) {int t = (((raw & 0x7fff) * 10) * 2989) >> 11 >> 8; return raw & 0x8000 ? -t : t;}
}

class X910Battery : public IOPMPowerSource {
    OSDeclareDefaultStructors(X910Battery)
    bool published = false;
    void number(const char *key, int64_t value) {
        const OSSymbol *symbol = OSSymbol::withCString(key);
        OSNumber *n = OSNumber::withNumber((unsigned long long)value, 32);
        if (symbol && n) setPSProperty(symbol, n);
        OSSafeReleaseNULL(n); OSSafeReleaseNULL(symbol);
    }
    void flag(const char *key, bool value) {
        const OSSymbol *symbol = OSSymbol::withCString(key);
        if (symbol) setPSProperty(symbol, value ? kOSBooleanTrue : kOSBooleanFalse);
        OSSafeReleaseNULL(symbol);
    }
public:
    // One reading of the gauge and the charger status; publishes once the first complete reading is in.
    bool refresh() {
        const int soc = readSram(kSramSoc), mv = readSram(kSramVbatAvg), ma = readSram(kSramCurrentAvg), temp = readSram(kSramTemp);
        const int status1 = readByte(kCharger, kChgStatus1), status2 = readByte(kCharger, kChgStatus2);
        native_battery_stats[6] = native_battery_stats[6] + 1;
        native_battery_stats[7] = int32_t(gI2c.done);
        native_battery_stats[8] = int32_t(gTimeouts | gFailures << 16);
        if (soc < 0 || mv < 0 || ma < 0) return false;
        const int permille = socPermille(soc), percent = permille >= 1000 ? 100 : (permille + 5) / 10;
        const int voltage = millivolts(mv), current = milliamps(ma);
        const bool external = status1 >= 0 && (status1 & 1);           // VBUS_POK
        const bool charging = external && status2 >= 0 && (status2 & (1 << 3)) && !(status2 & (1 << 5));   // CHG_ON, not TOPOFF
        const bool full = external && (percent >= 100 || (status2 >= 0 && (status2 & (1 << 5))));
        x910_battery_diag[15] = (x910_battery_diag[15] & int32_t(0xffff0000)) | (status1 & 0xff) | (status2 & 0xff) << 8;
        setBatteryInstalled(true);
        setExternalConnected(external);
        setExternalChargeCapable(external);
        setIsCharging(charging);
        setAtCriticalLevel(!external && percent <= 2);
        setCurrentCapacity(unsigned(percent));
        setMaxCapacity(100);
        setVoltage(unsigned(voltage > 0 ? voltage : 0));
        setAmperage(current);
        setTimeRemaining(0xffff);
        flag("FullyCharged", full);
        number("InstantAmperage", current);
        if (temp >= 0) number("Temperature", decicelsius(temp) * 10);   // hundredths of a degree, as AppleSmartBattery
        number("DesignCapacity", kDesignMah);
        number("AppleRawMaxCapacity", kDesignMah);
        number("NominalChargeCapacity", kDesignMah);
        number("AppleRawCurrentCapacity", int64_t(kDesignMah) * permille / 1000);
        OSDictionary *adapter = OSDictionary::withCapacity(2);
        if (adapter) {
            const OSSymbol *key = OSSymbol::withCString(kIOPMPSAdapterDetailsKey);
            if (key) setPSProperty(key, adapter);
            OSSafeReleaseNULL(key);
            adapter->release();
        }
        native_battery_stats[1] = percent; native_battery_stats[2] = voltage; native_battery_stats[3] = current;
        native_battery_stats[4] = temp >= 0 ? decicelsius(temp) : -9999;
        native_battery_stats[5] = 1 | external << 1 | charging << 2 | full << 3;
        native_battery_stats[11] = kDesignMah; native_battery_stats[12] = kDesignMah;
        if (!published) {
            published = true;
            registerService();
            native_battery_stats[0] = 4;
            x910_battery_diag[0] = 5;
        }
        updateStatus();
        return true;
    }
};
OSDefineMetaClassAndStructors(X910Battery, IOPMPowerSource)

namespace {
void batteryThread(void *parameter, wait_result_t) {
    const unsigned level = unsigned(uintptr_t(parameter));
    x910_battery_diag[0] = 1;
    IOSleep(20000);   // after the boot's busiest seconds; powerd only needs the service before it reads the battery
    Window gcc = {}, pins = {}, se = {};
    if (!mapWindow(gcc, kGcc, 0x80000) || !mapWindow(pins, kTlmmPins, 0x2000)) {x910_battery_diag[0] = -1; unmap(gcc); unmap(pins); return;}
    auto g = [&](uint32_t offset) {return gcc.va[offset / 4];};
    // S_AHB has hardware clock gating (hwcg bit 1, gcc-sm8550.c): idle, it reads CLK_OFF although voted, as Linux skips its halt check.
    auto clocksOn = [&]() {return !(g(kS8Cbcr) & kClkOff) && !(g(kCoreCbcr) & kClkOff) && (!(g(kAhbCbcr) & kClkOff) || (g(kAhbCbcr) & 2u));};
    auto record = [&]() {
        x910_battery_diag[1] = int32_t(g(kVote0)); x910_battery_diag[2] = int32_t(g(kVote2));
        x910_battery_diag[3] = int32_t(g(kS8Cbcr)); x910_battery_diag[4] = int32_t(g(kCoreCbcr)); x910_battery_diag[5] = int32_t(g(kAhbCbcr));
        x910_battery_diag[6] = int32_t(g(kS8Rcg));
    };
    record();
    x910_battery_diag[7] = int32_t(pins.va[0]); x910_battery_diag[8] = int32_t(pins.va[0x1000 / 4]);
    if (!clocksOn() && level >= 2) {
        gcc.va[kVote0 / 4] = g(kVote0) | kCoreVote | kAhbVote;
        gcc.va[kVote2 / 4] = g(kVote2) | kS8Vote;
        __builtin_arm_dsb(0xf);
        for (int i = 0; i < 100 && !clocksOn(); ++i) IODelay(10);
        record();
    }
    if (!clocksOn()) {x910_battery_diag[0] = -2; unmap(gcc); unmap(pins); return;}
    x910_battery_diag[0] = 2;
    if (!mapWindow(se, kSe8, 0x4000)) {x910_battery_diag[0] = -3; unmap(gcc); unmap(pins); return;}
    const GeniIo io = {seRead, seWrite, const_cast<uint32_t *>(se.va)};
    auto seRecord = [&]() {
        x910_battery_diag[9] = int32_t(seRead(io.ctx, GENI_FW_REVISION)); x910_battery_diag[10] = int32_t(seRead(io.ctx, GENI_CLK_CFG));
        x910_battery_diag[11] = int32_t(seRead(io.ctx, GENI_SCL_COUNTERS)); x910_battery_diag[12] = int32_t(seRead(io.ctx, GENI_IF_DISABLE));
    };
    seRecord();
    uint32_t config = 0;
    if (geni_i2c_prepare(&gI2c, &io, kGauge, &config)) {
        const bool i2cFirmware = ((seRead(io.ctx, GENI_FW_REVISION) >> 8) & 0xff) == GENI_PROTO_I2C;
        if (level < 3 || !i2cFirmware || (seRead(io.ctx, GENI_IF_DISABLE) & 1)) {x910_battery_diag[0] = -4; unmap(gcc); unmap(pins); return;}
        seWrite(io.ctx, 0x7c, 0);                              // SE_GENI_CLK_SEL: the 19.2 MHz source
        seWrite(io.ctx, GENI_CLK_CFG, (2u << 4) | 1u);         // divider 2, enabled
        seWrite(io.ctx, GENI_SCL_COUNTERS, (5u << 20) | (12u << 10) | 24u);
        seRecord();
        if (geni_i2c_prepare(&gI2c, &io, kGauge, &config)) {x910_battery_diag[0] = -5; unmap(gcc); unmap(pins); return;}
    }
    x910_battery_diag[0] = 3;
    x910_battery_diag[13] = readWord(kGauge, kFgDeviceId);
    x910_battery_diag[14] = readByte(kCharger, kChgDeviceId);
    if (x910_battery_diag[13] < 0) {x910_battery_diag[0] = -6; unmap(gcc); unmap(pins); return;}
    x910_battery_diag[0] = 4;
    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) {x910_battery_diag[0] = -7; return;}
    x910_battery_static_init();
    if (OSMetaClass::postModLoad(handle)) {x910_battery_diag[0] = -8; return;}
    X910Battery *battery = OSTypeAlloc(X910Battery);
    if (!battery || !battery->init() || !battery->attach(IOService::getPlatform())) {
        if (battery) battery->release();
        x910_battery_diag[0] = -9;
        return;
    }
    native_battery_stats[0] = 1;
    for (;;) {
        battery->refresh();
        IOSleep(kRefreshSeconds * 1000);
    }
}
}

// Replaces the empty sheng_battery_probe of display/X910Display27Stubs.cpp (called by native_legacy_display_late_probe).
extern "C" void sheng_battery_probe(void) {
    unsigned level = 0;
    if (!PE_parse_boot_argn("x910-battery", &level, sizeof level) || !level || level > 3 || x910_battery_diag[0]) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(batteryThread, reinterpret_cast<void *>(uintptr_t(level)), &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else x910_battery_diag[0] = -10;
}
