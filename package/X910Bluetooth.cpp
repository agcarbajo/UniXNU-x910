// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 Bluetooth, first step (boot argument x910-bt): power the WCN7850's Bluetooth side and talk HCI to its ROM over the four-wire UART
// on QUP SE14, to prove the transport before any firmware download or iPadOS work.
//
// Board facts (the owner's Ubuntu port, sources/ubuntu-x910-ref kernel/dts/sm8550-samsung-gts9uwifi.dts, and Linux sm8550.dtsi):
// uart14 = GENI SE6 of QUP wrapper 2 at 0x898000 (wrapper 0x8c0000), clock GCC_QUPV3_WRAP2_S6_CLK (vote 0x52010 bit 10, CBCR 0x1e754,
// RCG 0x1e760, 16-bit M/N), wrapper clocks core/core_2x/m_ahb/s_ahb (0x52010 bits 0, 3, 2, 1). Pins: TX/RX GPIO 78/79 and CTS/RTS
// GPIO 76/77, function 1 (qup2_se6), 2 mA, TX/RX pulled up, CTS/RTS pulled down. BT_EN = GPIO 81 (plain GPIO, 16 mA, no pull); the
// WCN7850 PMU and its rails are the Wi-Fi driver's (sheng-wifi), shared. Firmware for the next step: qca/hmtbtfw20.tlv + hmtnv20.b21.
// Protocol (Linux btqca.c/hci_qca.c, QCA_WCN7850): 115200 8N1 with CTS/RTS, BT_EN low 50 ms then high, ~150 ms to boot, then the vendor
// command 0xFC00 with EDL_PATCH_VER_REQ (0x19) answered by a Command Complete; HCI Read Local Version (0x1001) works on the ROM too.
//
//  x910-bt=1  read only: GCC votes/branches/RCG, the six TLMM pins, and the SE's firmware revision when its clocks already run.
//  x910-bt=2  vote the clocks, set the RCG to 7.3728 MHz (GPLL0 even, M/N 384/15625: 115200 x 16 x 4), set the pins, start the UART in
//             FIFO mode, pulse BT_EN, send the version request and Read Local Version, record what comes back, then BT_EN low again.
// Everything runs on its own kernel thread, polled (no interrupt line); the chip is left powered down.
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <kern/clock.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>

// [bt] row (storage/BootLog.c): [0] stage (1 thread, 2 clocks on, 3 RCG set, 4 pins set, 5 UART firmware found, 6 UART started, 7 BT_EN
// high, 8 version request sent, 9 an answer came, 10 Read Local Version answered; negative: the failing step), [1] GCC 0x52010 before,
// [2] S6 CBCR, [3] RCG CMD, [4] RCG CFG, [5] SE FW revision, [6] QUP wrapper hardware version, [7] TLMM 81 config, [8] TLMM 76 config,
// [9] bytes received for the version request, [10] bytes received for Read Local Version, [11] RX FIFO depth | TX depth << 16,
// [12] S_IRQ status seen, [13] M_IRQ status seen, [14] clock divider | oversampling << 8, [15] ms from BT_EN high to the first byte.
// x910_bt_text: the received bytes in hex ("v:" version answer, "r:" Read Local Version answer).
extern "C" {volatile int32_t x910_bt_stats[16]; char x910_bt_text[96];}

namespace {
constexpr uint64_t kGcc = 0x100000, kTlmm = 0xf100000, kSe = 0x898000, kWrap = 0x8c0000;
constexpr uint32_t kVote2 = 0x52010, kWrapBits = (1u << 0) | (1u << 1) | (1u << 2) | (1u << 3), kS6Bit = 1u << 10;
constexpr uint32_t kS6Cbcr = 0x1e754, kS6Rcg = 0x1e760, kCoreCbcr = 0x233d4, kMahbCbcr = 0x233cc, kSahbCbcr = 0x233d0;
constexpr uint32_t kClkOff = 1u << 31;
constexpr unsigned kPinCts = 76, kPinRts = 77, kPinTx = 78, kPinRx = 79, kPinEn = 81, kFirstPin = 76, kPins = 6;
// GENI / UART registers (geni-se.h, qcom-geni-se.c, qcom_geni_serial.c).
constexpr uint32_t kForceDefault = 0x20, kOutputCtrl = 0x24, kCgcCtrl = 0x28, kMClkCfg = 0x48, kSClkCfg = 0x4c;
constexpr uint32_t kIfDisable = 0x64, kFwRevision = 0x68, kLoopback = 0x22c, kTxTransCfg = 0x25c, kTxWordLen = 0x268, kTxStopLen = 0x26c;
constexpr uint32_t kTxTransLen = 0x270, kRxTransCfg = 0x280, kRxWordLen = 0x28c, kRxStale = 0x294, kTxParity = 0x2a4, kRxParity = 0x2a8;
constexpr uint32_t kManualRfr = 0x2ac, kByteGran = 0x254, kDmaModeEn = 0x258, kTxPack0 = 0x260, kTxPack1 = 0x264, kRxPack0 = 0x284;
constexpr uint32_t kRxPack1 = 0x288, kMCmd0 = 0x600, kMCmdCtrl = 0x604, kMIrqStatus = 0x610, kMIrqClear = 0x618;
constexpr uint32_t kSCmd0 = 0x630, kSCmdCtrl = 0x634, kSIrqStatus = 0x640, kSIrqClear = 0x648, kTxFifo = 0x700;
constexpr uint32_t kRxFifo = 0x780, kRxFifoStatus = 0x804, kRxWatermark = 0x810, kRxRfrWatermark = 0x814;
constexpr uint32_t kDmaTxIrqClr = 0xc44, kDmaRxIrqClr = 0xd44, kGsiEventEn = 0xe18, kSeIrqEn = 0xe1c, kHwParam0 = 0xe24, kHwParam1 = 0xe28;
constexpr uint32_t kDmaGeneralCfg = 0xe30;
constexpr uint32_t kUartCtsMask = 1u << 1, kStartTx = 1u << 27, kStartRead = 1u << 27, kCmdDone = 1u << 0, kCmdCancel = 1u << 2;
constexpr uint32_t kRxLast = 1u << 31;
// FIFO packing, 8-bit words, four per FIFO word, LSB first: geni_se_config_packing(se, 8, 4, false, true, true).
constexpr uint32_t kPack0 = 0x0e | (0x10eu << 10), kPack1 = 0x20e | (0x30fu << 10);

struct Window {IOMemoryMap *map; volatile uint32_t *va;};
bool mapWindow(Window &w, uint64_t base, uint64_t size) {
    IODeviceMemory *memory = IODeviceMemory::withRange(base, size);
    w.map = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache) : nullptr;
    if (memory) memory->release();
    w.va = w.map ? reinterpret_cast<volatile uint32_t *>(w.map->getVirtualAddress()) : nullptr;
    return w.va != nullptr;
}
void unmap(Window &w) {if (w.map) w.map->release(); w = {};}
uint32_t rd(const Window &w, uint32_t offset) {return w.va[offset / 4];}
void wr(const Window &w, uint32_t offset, uint32_t value) {w.va[offset / 4] = value; __builtin_arm_dsb(0xf);}

int gStage;
void stage(int s) {gStage = s; x910_bt_stats[0] = s;}
void fail(int s) {x910_bt_stats[0] = -s;}

unsigned gText;
void textAppend(const char *s) {while (*s && gText + 1 < sizeof x910_bt_text) x910_bt_text[gText++] = *s++; x910_bt_text[gText] = 0;}
void textHex(const uint8_t *b, unsigned n) {
    for (unsigned i = 0; i < n && gText + 3 < sizeof x910_bt_text; ++i) {
        x910_bt_text[gText++] = "0123456789abcdef"[b[i] >> 4];
        x910_bt_text[gText++] = "0123456789abcdef"[b[i] & 15];
    }
    x910_bt_text[gText] = 0;
}

// TLMM config register: pull [1:0] (0 none, 1 down, 3 up), function [5:2], drive [8:6] (mA / 2 - 1), output enable bit 9.
uint32_t pinCfg(unsigned function, unsigned mA, unsigned pull, bool oe) {return pull | function << 2 | (mA / 2 - 1) << 6 | (oe ? 1u << 9 : 0);}

struct Uart {
    Window se;
    uint8_t rx[128];
    unsigned rxCount;
    uint32_t sSeen, mSeen;
    // Drains the RX FIFO into rx (geni_se RX_FIFO_STATUS: word count 24:0, last word partial bit 31, its valid bytes 30:28).
    void drain() {
        const uint32_t s = rd(se, kSIrqStatus), m = rd(se, kMIrqStatus);
        sSeen |= s; mSeen |= m;
        if (s) wr(se, kSIrqClear, s);
        const uint32_t status = rd(se, kRxFifoStatus);
        uint32_t words = status & 0x1ffffff;
        for (uint32_t i = 0; i < words; ++i) {
            const uint32_t word = rd(se, kRxFifo);
            unsigned bytes = 4;
            if (i + 1 == words && (status & kRxLast)) {const unsigned last = (status >> 28) & 7; if (last) bytes = last;}
            for (unsigned b = 0; b < bytes && rxCount < sizeof rx; ++b) rx[rxCount++] = uint8_t(word >> (8 * b));
        }
    }
    // Sends up to 8 bytes as one TX command; waits for its done bit (bounded).
    bool send(const uint8_t *bytes, unsigned n) {
        wr(se, kMIrqClear, kCmdDone);
        wr(se, kTxTransLen, n);
        wr(se, kMCmd0, kStartTx);
        for (unsigned at = 0; at < n; at += 4) {
            uint32_t word = 0;
            for (unsigned b = 0; b < 4 && at + b < n; ++b) word |= uint32_t(bytes[at + b]) << (8 * b);
            wr(se, kTxFifo, word);
        }
        for (int i = 0; i < 200; ++i) {
            const uint32_t m = rd(se, kMIrqStatus);
            mSeen |= m;
            if (m & kCmdDone) {wr(se, kMIrqClear, m); return true;}
            IODelay(250);
        }
        wr(se, kMCmdCtrl, kCmdCancel);   // a TX that never drained (CTS held off by a silent controller)
        IODelay(1000);
        wr(se, kMIrqClear, 0xffffffffu);
        return false;
    }
    // Collects bytes until `want` arrived or `ms` passed; returns how many came.
    unsigned collect(unsigned want, unsigned ms) {
        const unsigned start = rxCount;
        for (unsigned t = 0; t < ms && rxCount - start < want; ++t) {drain(); if (rxCount - start < want) IOSleep(1);}
        drain();
        return rxCount - start;
    }
};

void btThread(void *parameter, wait_result_t) {
    const unsigned level = unsigned(uintptr_t(parameter));
    stage(1);
    IOSleep(45000);   // after the Wi-Fi probe powered the WCN7850 PMU (sheng-wifi) and the boot's busiest seconds
    Window gcc = {}, pins = {}, wrap = {};
    Uart u = {};
    if (!mapWindow(gcc, kGcc, 0x80000) || !mapWindow(pins, kTlmm + kFirstPin * 0x1000ull, kPins * 0x1000ull)) {fail(1); unmap(gcc); unmap(pins); return;}
    auto g = [&](uint32_t offset) {return rd(gcc, offset);};
    auto pin = [&](unsigned n) -> volatile uint32_t & {return pins.va[(n - kFirstPin) * 0x1000 / 4];};
    x910_bt_stats[1] = int32_t(g(kVote2)); x910_bt_stats[2] = int32_t(g(kS6Cbcr));
    x910_bt_stats[3] = int32_t(g(kS6Rcg)); x910_bt_stats[4] = int32_t(g(kS6Rcg + 4));
    x910_bt_stats[7] = int32_t(pin(kPinEn)); x910_bt_stats[8] = int32_t(pin(kPinCts));
    // A branch with hardware clock gating may read CLK_OFF while voted (gcc-sm8550.c hwcg bit 1).
    auto on = [&](uint32_t cbcr) {const uint32_t v = g(cbcr); return !(v & kClkOff) || (v & 2u);};
    auto clocksOn = [&]() {return on(kS6Cbcr) && on(kCoreCbcr) && on(kMahbCbcr) && on(kSahbCbcr);};
    if (level >= 2) {
        wr(gcc, kVote2, g(kVote2) | kWrapBits | kS6Bit);
        for (int i = 0; i < 100 && !clocksOn(); ++i) IODelay(10);
    }
    if (!clocksOn()) {fail(2); unmap(gcc); unmap(pins); return;}
    stage(2);
    if (mapWindow(wrap, kWrap, 0x1000)) {x910_bt_stats[6] = int32_t(rd(wrap, 4)); unmap(wrap);}
    if (!mapWindow(u.se, kSe, 0x4000)) {fail(3); unmap(gcc); unmap(pins); return;}
    x910_bt_stats[5] = int32_t(rd(u.se, kFwRevision));
    const bool uartFirmware = ((rd(u.se, kFwRevision) >> 8) & 0xff) == 2;
    if (level < 2) {stage(uartFirmware ? 5 : 2); unmap(u.se); unmap(gcc); unmap(pins); return;}
    // RCG: GPLL0 even (source 6), pre-divider 1, dual-edge M/N 384/15625 = 7.3728 MHz (clk-rcg2.c __clk_rcg2_configure).
    {
        const uint32_t m = 384, n = 15625, mask = 0xffff;
        wr(gcc, kS6Rcg + 8, (g(kS6Rcg + 8) & ~mask) | m);
        wr(gcc, kS6Rcg + 12, (g(kS6Rcg + 12) & ~mask) | (~(n - m) & mask));
        wr(gcc, kS6Rcg + 16, (g(kS6Rcg + 16) & ~mask) | (~n & mask));
        const uint32_t cfgMask = 0x1f | (7u << 8) | (3u << 12) | (1u << 20);
        wr(gcc, kS6Rcg + 4, (g(kS6Rcg + 4) & ~cfgMask) | 1u | (6u << 8) | (2u << 12));
        wr(gcc, kS6Rcg, g(kS6Rcg) | 1u);
        int i = 0;
        while (i < 500 && (g(kS6Rcg) & 1u)) {IODelay(1); ++i;}
        x910_bt_stats[3] = int32_t(g(kS6Rcg)); x910_bt_stats[4] = int32_t(g(kS6Rcg + 4));
        if (i == 500) {fail(4); unmap(u.se); unmap(gcc); unmap(pins); return;}
    }
    stage(3);
    // Pins: BT_EN low first, then the UART pins to the QUP.
    pins.va[(kPinEn - kFirstPin) * 0x1000 / 4 + 1] = 0;
    pin(kPinEn) = pinCfg(0, 16, 0, true);
    pin(kPinTx) = pinCfg(1, 2, 3, false); pin(kPinRx) = pinCfg(1, 2, 3, false);
    pin(kPinCts) = pinCfg(1, 2, 1, false); pin(kPinRts) = pinCfg(1, 2, 1, false);
    __builtin_arm_dsb(0xf);
    x910_bt_stats[7] = int32_t(pin(kPinEn)); x910_bt_stats[8] = int32_t(pin(kPinCts));
    stage(4);
    if (!uartFirmware || (rd(u.se, kIfDisable) & 1)) {fail(5); unmap(u.se); unmap(gcc); unmap(pins); return;}
    stage(5);
    // qcom_geni_serial_port_setup + geni_se_init + set_termios (FIFO mode, 8N1, hardware flow control, automatic RFR).
    const uint32_t hw1 = rd(u.se, kHwParam1), hw0 = rd(u.se, kHwParam0);
    unsigned rxDepth = (hw1 >> 16) & 0x3f, txDepth = (hw0 >> 16) & 0x3f;
    if (!rxDepth) rxDepth = 16;
    if (!txDepth) txDepth = 16;
    x910_bt_stats[11] = int32_t(rxDepth | txDepth << 16);
    wr(u.se, kSCmdCtrl, kCmdCancel); IODelay(100); wr(u.se, kMCmdCtrl, kCmdCancel); IODelay(100);
    wr(u.se, kGsiEventEn, 0);
    wr(u.se, kMIrqClear, 0xffffffffu); wr(u.se, kSIrqClear, 0xffffffffu);
    wr(u.se, kDmaTxIrqClr, 0xffffffffu); wr(u.se, kDmaRxIrqClr, 0xffffffffu);
    wr(u.se, kSeIrqEn, 0xffffffffu);
    wr(u.se, kCgcCtrl, rd(u.se, kCgcCtrl) | 0x7f);
    wr(u.se, kDmaGeneralCfg, rd(u.se, kDmaGeneralCfg) | 0xf);
    wr(u.se, kOutputCtrl, 0x7f);
    wr(u.se, kForceDefault, 1);
    wr(u.se, kDmaModeEn, rd(u.se, kDmaModeEn) & ~1u);
    wr(u.se, kRxWatermark, 2);
    wr(u.se, kRxRfrWatermark, rxDepth - 2);
    wr(u.se, kTxPack0, kPack0); wr(u.se, kTxPack1, kPack1); wr(u.se, kRxPack0, kPack0); wr(u.se, kRxPack1, kPack1);
    wr(u.se, kByteGran, 0);
    wr(u.se, kRxStale, 10 * 16);
    // Oversampling 32, halved from QUP 2.5 (qcom_geni_serial_set_termios); 7.3728 MHz / (115200 x 16) = 4.
    const uint32_t ver = uint32_t(x910_bt_stats[6]);
    const unsigned sampling = ver >= 0x20050000u ? 16 : 32, div = 7372800u / (115200u * sampling);
    x910_bt_stats[14] = int32_t(div | sampling << 8);
    wr(u.se, kLoopback, 0);
    wr(u.se, kTxTransCfg, rd(u.se, kTxTransCfg) & ~(kUartCtsMask | 1u));
    wr(u.se, kTxParity, rd(u.se, kTxParity) & ~1u);
    wr(u.se, kRxTransCfg, rd(u.se, kRxTransCfg) & ~(1u << 3));
    wr(u.se, kRxParity, rd(u.se, kRxParity) & ~1u);
    wr(u.se, kTxWordLen, 8); wr(u.se, kRxWordLen, 8); wr(u.se, kTxStopLen, 0);
    wr(u.se, kMClkCfg, (div << 4) | 1u); wr(u.se, kSClkCfg, (div << 4) | 1u);
    wr(u.se, kManualRfr, 0);
    wr(u.se, kSCmd0, kStartRead);
    stage(6);
    u.drain(); u.rxCount = 0;
    // BT_EN pulse as hci_qca's qca_regulator_init: low 50 ms, high, then the controller boots.
    IOSleep(50);
    pins.va[(kPinEn - kFirstPin) * 0x1000 / 4 + 1] = 2;   // GPIO_IN_OUT bit 1: output high
    __builtin_arm_dsb(0xf);
    stage(7);
    uint64_t t0 = 0, t1 = 0;
    clock_get_uptime(&t0);
    for (int i = 0; i < 300 && !u.rxCount; ++i) {u.drain(); IOSleep(1);}
    if (u.rxCount) {clock_get_uptime(&t1); uint64_t ns = 0; absolutetime_to_nanoseconds(t1 - t0, &ns); x910_bt_stats[15] = int32_t(ns / 1000000);}
    if (u.rxCount) {textAppend("boot:"); textHex(u.rx, u.rxCount > 8 ? 8 : u.rxCount); textAppend(" ");}
    u.rxCount = 0;
    // EDL_PATCH_VER_REQ: H4 command, opcode 0xFC00, one parameter byte 0x19.
    static const uint8_t version[] = {0x01, 0x00, 0xfc, 0x01, 0x19};
    if (!u.send(version, sizeof version)) {x910_bt_stats[12] = int32_t(u.sSeen); x910_bt_stats[13] = int32_t(u.mSeen); fail(8);}
    else {
        stage(8);
        const unsigned got = u.collect(32, 1000);
        x910_bt_stats[9] = int32_t(got);
        textAppend("v:"); textHex(u.rx, got > 26 ? 26 : got);
        if (got) stage(9);
        u.rxCount = 0;
        static const uint8_t localVersion[] = {0x01, 0x01, 0x10, 0x00};   // HCI Read Local Version Information
        if (u.send(localVersion, sizeof localVersion)) {
            const unsigned r = u.collect(15, 500);
            x910_bt_stats[10] = int32_t(r);
            textAppend(" r:"); textHex(u.rx, r > 15 ? 15 : r);
            if (r && got) stage(10);
        }
    }
    x910_bt_stats[12] = int32_t(u.sSeen); x910_bt_stats[13] = int32_t(u.mSeen);
    // Leave the controller off: BT_EN low, the UART read cancelled.
    pins.va[(kPinEn - kFirstPin) * 0x1000 / 4 + 1] = 0;
    wr(u.se, kSCmdCtrl, kCmdCancel);
    unmap(u.se); unmap(gcc); unmap(pins);
}
}

// Called by the late probe (display/LegacyDisplayProbe.cpp native_legacy_display_late_probe).
extern "C" void x910_bt_probe(void) {
    unsigned level = 0;
    if (!PE_parse_boot_argn("x910-bt", &level, sizeof level) || !level || level > 2 || x910_bt_stats[0]) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(btThread, reinterpret_cast<void *>(uintptr_t(level)), &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else x910_bt_stats[0] = -20;
}
