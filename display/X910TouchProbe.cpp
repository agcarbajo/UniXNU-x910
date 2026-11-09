// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (Galaxy Tab S9 Ultra, SM8550) Goodix GT9916 touch for the iPadOS 27 (24A446) kernel. DRAFT, not built, not run.
//
// Origin: iPadOS 17 ci/X910LegacyDisplayProbe.cpp (CI worktree 02a9782f, file sha256 4fb0d1f4...), lines 424-1248, the code that
// made touch work on hardware in C42/C43 (menu entry 8, x910-touch-probe=5). Every hardware sequence below (GCC votes, TLMM GPIO
// 24/25 and 44/45, RPMh LDO12B/LDO14B through apps RSC DRV2 TCS 0, SE4 GPI mode, GPI_DMA1 GPII/ring/channel programming, SMMU
// streams 0xb6 + 0xa3 through sheng's SmmuBypass.h, dc civac by VA, GT9916 Berlin protocol) is copied unchanged, including the
// order, delays and the C29-C39 comments that explain them. Only the glue around it changes for iPadOS 27:
//   * Entry: native_touch_probe() (called by the vendored sheng LegacyDisplayProbe.cpp, native_legacy_display_late_probe, from
//     bsd_autoconf) replaces x910_touch_probe() (called by the 17 x910_display_after_data). It still only arms a thread call:
//     nothing touches the SoC until x910-touch-delay seconds later (default 120, as in 17).
//   * Reporting: iPadOS 27 has no x910_report_file_write (the 17 Data report file). The TOUCH/TOUCH2/RPMH/TOUCH4/SMMU/TOUCH6/GPI*
//     lines are composed into x910_touch_report[] and mirrored into rows 24..47 of boot_progress_page_text when that symbol exists
//     (weak import; the X910 storage archive's BootLogDefaults.o defines it, and sheng's BootLog.c with sheng-log=1 writes non-empty
//     page rows to the UFS log every 2 s under "[page]"). UNCERTAIN: confirm on the first 27 run that the rows reach the log.
//   * HID: iPadOS 27 NativeHidInput (sheng drivers/ShengHidInput, source API) has no seqlock polling timer for touch any more; it
//     registers a sink with native_touch_set_sink() and sends a report only when the producer calls it. This file defines that
//     setter and calls the sink after every published frame (the 17 build used the timer-polled NativeHidInput d16d2192).
//   * Dropped from 17: X910UITest.inc (x910-test bit 2 synthetic taps), the cs_text_fixup fields of TOUCH6 (21H461 dyld fixup),
//     the GPU/display report sections that lived in the same 17 file.
// The seqlock and the axis units are those of the 17 code and of sheng's NativeHidInput: X 0..30480 (long axis), Y 0..20320.
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <kern/task.h>
#include <kern/thread_call.h>
#include <kern/clock.h>
#include <pexpert/pexpert.h>
#include <string.h>
extern "C" {
#include "SmmuBypass.h"   // sheng package/SmmuBypass.h (= tree kits/x910/SmmuBypass.h), byte-identical to the 17 ci/SmmuBypass.h
}

extern "C" {
// The contacts as sheng's NativeHidInput reads them (extern "C" imports in NativeHidInput.cpp): a seqlock over the fingers down.
volatile uint32_t native_touch_seq,native_touch_count,native_touch_hid_reports;
volatile int native_touch_xs[12],native_touch_ys[12],native_touch_ids[12];
extern volatile uint32_t native_hid_stage;   // sheng HidInputProbe.cpp (3 = native_hid_input_probe finished)
// Text of the last report (the 17 Data report's touch section) and how often it was rebuilt.
char x910_touch_report[4096];
volatile uint32_t x910_touch_report_seq,x910_touch_sink_calls;
// sheng BootLog.c dumps the non-empty rows of this array every 2 s with sheng-log=1; X910 BootLogDefaults.o gives a weak default.
extern char boot_progress_page_text[48][120] __attribute__((weak_import));
}
static void x910_touch_report_now(void);

// x910-touch-probe=1, stage 1 of docs/touch-x910-plan.md: read-only state of the Goodix GT9916 path left by the boot
// chain. GCC branch-clock CBCRs (bit 31 CLK_OFF) of the QUPv3 wrapper 1 and its SE4 (I2C4 at 0xa90000), TLMM GPIO 24
// (reset) and 25 (interrupt) CFG/IN_OUT, and only when every one of those clocks is running, the SE4's firmware revision
// (protocol in bits 15:8), FIFO-interface-disable and status words. Offsets: Linux 7.2-rc3 gcc-sm8550.c, geni-se.h,
// sm8550.dtsi (facts of the SoC). Nothing is written. GPIO 36-39 are TrustZone-reserved and never read.
volatile uint32_t x910_touch_stage,x910_touch_clk[5],x910_touch_gpio[4],x910_touch_se[4];
static uint32_t x910_mmio_read(uint64_t physical,uint32_t offset) {
    IODeviceMemory *memory=IODeviceMemory::withRange(physical,0x1000);
    IOMemoryMap *map=memory?memory->map(kIOMapAnywhere|kIOMapInhibitCache):nullptr;
    uint32_t value=0xffffffff;
    if(map)value=*reinterpret_cast<volatile uint32_t *>(map->getVirtualAddress()+offset);
    OSSafeReleaseNULL(map);OSSafeReleaseNULL(memory);
    return value;
}
// x910-touch-probe=2 and 3, stages 2 and 3: C26 showed the boot chain leaves the SE4 serial and slave-AHB clocks off and
// the GT9916 in reset (GPIO 24 and 25 low, inputs with pull-down). Each step is reported:
//  A. GCC branch vote register 0x152008 and the SE4 RCG (CMD 0x1184f0, CFG 0x1184f4), read only.
//  P. Level 3 only (C27: reset released, the interrupt line never rose in 3 s): power the controller as Linux does, with
//     active-only RPMh votes for LDO12B 1.8 V (VDDIO) and LDO14B 3.2 V (AVDD): voltage, HPM mode (7), enable, at the
//     addresses cmd-db (0x81c60000) gives for "ldob12"/"ldob14", sent through active TCS 0 of the apps RSC DRV2
//     (0x17a20000, TCS block +0xd00, sm8550.dtsi) and polled to completion. Layouts: Linux cmd-db.c, rpmh-rsc.c,
//     qcom-rpmh-regulator.c (facts of the SoC firmware interface).
//  B. Reset: GPIO 24 driven low for 10 ms (level 3), then high (IN_OUT bit 1, then CFG OE, function 0, 2 mA, no pull).
//     GPIO 25 stays an input with pull-down, so it reads 0 unless a powered controller drives its idle-high interrupt
//     line; sampled every 0.5 ms for 3 s (first high in ms, high samples, edges, final level, GPIO 24 input).
//  C. Vote the SE4 and wrapper slave-AHB clocks on (bits 26 and 21 of 0x152008, gcc-sm8550.c). The SE4 clock must clear
//     CLK_OFF; the slave AHB has hardware gating (CBCR bit 1, hwcg in gcc-sm8550.c) and reads CLK_OFF while idle, so at
//     level 3 its vote is what counts (Linux skips that halt check too).
//  D. With the clocks running, the SE4 words of stage 1.
// The SE4 is not configured and no I2C transfer is made.
// 27 NOTE (uncertain): iPadOS 17 never let another driver use RPMh TCS 0 of DRV2 at the same time. On 27 sheng's GPU kits
// (sheng-gpu-power, gpu1) also vote through RPMh (QcomRpmh.c / ShengGmuVotes.c). If both run, check which TCS they use; a
// concurrent writer of TCS 0 would corrupt either request. The 17 X910 ran the touch with sheng-gpu-power=9 and no failure.
volatile uint32_t x910_touch_vote,x910_touch_rcg[2],x910_touch_irq[5]={0xffffffff,0,0,0,0};
volatile uint32_t x910_touch_rsc[3],x910_touch_ldo[2],x910_touch_cmd[6];   // rsc: id, TCS 0 status, TCS 0 enable before
struct X910Mmio { IODeviceMemory *memory; IOMemoryMap *map; volatile uint32_t *base; };
static bool x910_mmio_open(X910Mmio &m,uint64_t physical,uint64_t size=0x1000) {
    m.memory=IODeviceMemory::withRange(physical,size);
    m.map=m.memory?m.memory->map(kIOMapAnywhere|kIOMapInhibitCache):nullptr;
    m.base=m.map?reinterpret_cast<volatile uint32_t *>(m.map->getVirtualAddress()):nullptr;
    return m.base!=nullptr;
}
static void x910_mmio_close(X910Mmio &m) {OSSafeReleaseNULL(m.map);OSSafeReleaseNULL(m.memory);m.base=nullptr;}
static void x910_touch_line2(char *out,unsigned long capacity) {
    snprintf(out,capacity,"TOUCH2 st=%u vote=%x rcg=%x/%x clk=%x/%x irq=%d/%u/%u/%u/%u se=%x/%x/%x/%x\n"
      "RPMH rsc=%x/%x/%x ldo14=%x ldo12=%x cmd=%x/%x/%x/%x/%x/%x",x910_touch_stage,
      x910_touch_vote,x910_touch_rcg[0],x910_touch_rcg[1],x910_touch_clk[0],x910_touch_clk[2],(int)x910_touch_irq[0],
      x910_touch_irq[1],x910_touch_irq[2],x910_touch_irq[3],x910_touch_irq[4],
      x910_touch_se[0],x910_touch_se[1],x910_touch_se[2],x910_touch_se[3],
      x910_touch_rsc[0],x910_touch_rsc[1],x910_touch_rsc[2],x910_touch_ldo[0],x910_touch_ldo[1],
      x910_touch_cmd[0],x910_touch_cmd[1],x910_touch_cmd[2],x910_touch_cmd[3],x910_touch_cmd[4],x910_touch_cmd[5]);
}
// cmd-db lookup: header {u32 version; u8 magic[4]; 8 x rsc_hdr (16 bytes: slv_id, header_offset, data_offset, cnt, ...);
// u32 checksum; u32 reserved} then data; entries of 24 bytes {u8 id[8]; u32 priority[2]; u32 addr; u16 len, offset}.
// Byte reads only (device mapping).
static unsigned x910_db16(volatile uint8_t *bytes,unsigned at) {return (unsigned)bytes[at]|(unsigned)bytes[at+1]<<8;}
static uint32_t x910_cmd_db_addr(volatile uint32_t *db,const char *name) {
    volatile uint8_t *bytes=reinterpret_cast<volatile uint8_t *>(db);
    if(bytes[4]!=0xdb || bytes[5]!=0x30 || bytes[6]!=0x03 || bytes[7]!=0x0c)return 0xffffffff;
    const unsigned data=8+8*16+8;size_t length=strlen(name);
    for(unsigned slave=0;slave<8;++slave) {
        unsigned header=8+slave*16;
        if(!x910_db16(bytes,header))break;
        unsigned entries=data+x910_db16(bytes,header+2),count=x910_db16(bytes,header+6);
        for(unsigned i=0;i<count && entries+i*24+24<=0x20000;++i) {
            unsigned at=entries+i*24;bool same=true;
            for(unsigned c=0;c<8 && same;++c)same=bytes[at+c]==(uint8_t)(c<length?name[c]:0);
            if(same)return (uint32_t)bytes[at+16]|(uint32_t)bytes[at+17]<<8|(uint32_t)bytes[at+18]<<16|(uint32_t)bytes[at+19]<<24;
        }
    }
    return 0;
}
// One active-only request on TCS 0: voltage (mV), mode, enable for one VRM resource, each response-required; returns
// after every command reports completion (CMD_STATUS bit 16) or 100 ms. Offsets: rpmh_rsc_reg_offset_ver_3_0 / ver_2_7.
static void x910_rpmh_ldo(volatile uint32_t *drv,bool v3,uint32_t address,uint32_t millivolts,volatile uint32_t *status) {
    volatile uint32_t *tcs=drv+0xd00/4;
    const unsigned stride=v3?24:20,wait=v3?0x20:0x10,control=v3?0x24:0x14,enable=v3?0x2c:0x1c;
    const unsigned msgid=v3?0x34:0x30,addr=v3?0x38:0x34,data=v3?0x3c:0x38,cstatus=v3?0x40:0x3c;
    const uint32_t value[3][2]={{0x0,millivolts},{0x8,7},{0x4,1}};
    tcs[control/4]=tcs[control/4]&~(1u<<24);tcs[control/4]=tcs[control/4]&~(1u<<16);
    tcs[enable/4]=0;tcs[wait/4]=0;
    for(unsigned j=0;j<3;++j) {
        tcs[(msgid+j*stride)/4]=8|(1u<<16)|(1u<<8);
        tcs[(addr+j*stride)/4]=address+value[j][0];
        tcs[(data+j*stride)/4]=value[j][1];
    }
    tcs[enable/4]=7;
    tcs[control/4]=1u<<16;tcs[control/4]=(1u<<16)|(1u<<24);
    for(unsigned t=0;t<10000;++t) {
        bool done=true;
        for(unsigned j=0;j<3;++j)done=done && (tcs[(cstatus+j*stride)/4]&(1u<<16));
        if(done)break;
        IODelay(10);
    }
    for(unsigned j=0;j<3;++j)status[j]=tcs[(cstatus+j*stride)/4];
    tcs[enable/4]=0;tcs[0x8/4]=1;   // IRQ_CLEAR for TCS 0
    tcs[control/4]=tcs[control/4]&~(1u<<24);tcs[control/4]=tcs[control/4]&~(1u<<16);
}
static void x910_touch_stage2(unsigned level) {
    X910Mmio vote={},rcg={},s_ahb={},tlmm24={},tlmm25={},cmddb={},rsc={};
    if(!x910_mmio_open(vote,0x152000) || !x910_mmio_open(rcg,0x118000) || !x910_mmio_open(s_ahb,0x123000)
        || !x910_mmio_open(tlmm24,0x0f118000) || !x910_mmio_open(tlmm25,0x0f119000)
        || (level>=3 && (!x910_mmio_open(cmddb,0x81c60000,0x20000) || !x910_mmio_open(rsc,0x17a20000,0x10000)))) {
        x910_touch_stage=29;
    } else {
        x910_touch_vote=vote.base[0x8/4];x910_touch_rcg[0]=rcg.base[0x4f0/4];x910_touch_rcg[1]=rcg.base[0x4f4/4];
        x910_touch_stage=20;x910_touch_report_now();
        if(level>=3) {
            x910_touch_ldo[0]=x910_cmd_db_addr(cmddb.base,"ldob14");x910_touch_ldo[1]=x910_cmd_db_addr(cmddb.base,"ldob12");
            uint32_t id=rsc.base[0];bool v3=((id>>16)&0xff)==3;
            volatile uint32_t *tcs=rsc.base+0xd00/4;
            x910_touch_rsc[0]=id;x910_touch_rsc[1]=tcs[(v3?0x28:0x18)/4];x910_touch_rsc[2]=tcs[(v3?0x2c:0x1c)/4];
            x910_touch_stage=24;x910_touch_report_now();
            bool found=x910_touch_ldo[0] && x910_touch_ldo[0]!=0xffffffff && x910_touch_ldo[1] && x910_touch_ldo[1]!=0xffffffff;
            if(found) {
                x910_rpmh_ldo(rsc.base,v3,x910_touch_ldo[1],1800,x910_touch_cmd);
                x910_rpmh_ldo(rsc.base,v3,x910_touch_ldo[0],3200,x910_touch_cmd+3);
                IOSleep(10);
            }
            x910_touch_stage=found?25:27;x910_touch_report_now();
            tlmm24.base[1]=0;tlmm24.base[0]=0x200;IOSleep(10);
        }
        tlmm24.base[1]=2;tlmm24.base[0]=0x200;
        unsigned previous=tlmm25.base[1]&1,highs=0,edges=0;
        for(unsigned i=0;i<6000;++i) {
            unsigned now=tlmm25.base[1]&1;
            if(now) {++highs;if(x910_touch_irq[0]==0xffffffff)x910_touch_irq[0]=i/2;}
            if(now!=previous)++edges;
            previous=now;IODelay(500);
        }
        x910_touch_irq[1]=highs;x910_touch_irq[2]=edges;x910_touch_irq[3]=previous;x910_touch_irq[4]=tlmm24.base[1];
        x910_touch_stage=21;x910_touch_report_now();
        vote.base[0x8/4]=vote.base[0x8/4]|(1u<<26)|(1u<<21);
        bool running=false;
        for(unsigned i=0;i<1000 && !running;++i) {
            x910_touch_clk[0]=rcg.base[0x4e4/4];x910_touch_clk[2]=s_ahb.base[0x280/4];
            bool hardware_gated=level>=3 && (x910_touch_clk[2]&2) && (vote.base[0x8/4]&(1u<<21));
            running=!(x910_touch_clk[0]>>31) && (hardware_gated || !(x910_touch_clk[2]>>31));
            if(!running)IODelay(10);
        }
        x910_touch_vote=vote.base[0x8/4];
        x910_touch_stage=running?22:28;x910_touch_report_now();
        if(running) {
            x910_touch_se[0]=x910_mmio_read(0x00a90000,0x68);
            x910_touch_se[1]=x910_mmio_read(0x00a90000,0x64);
            x910_touch_se[2]=x910_mmio_read(0x00a90000,0x40);
            x910_touch_se[3]=x910_mmio_read(0x00a90000,0xe24);
            x910_touch_stage=23;x910_touch_report_now();
        }
    }
    x910_mmio_close(vote);x910_mmio_close(rcg);x910_mmio_close(s_ahb);x910_mmio_close(tlmm24);x910_mmio_close(tlmm25);
    x910_mmio_close(cmddb);x910_mmio_close(rsc);
}
// x910-touch-probe=4, stage 4 (after stage 3 powered the GT9916 and C28 showed the SE4 runs I2C firmware 0x303 with its
// FIFO disabled): the first I2C transfer, through GPI_DMA1 as Linux does it (gpi.c, i2c-qcom-geni.c, qcom-geni-se.c; facts
// of the SoC interface only). Reads the controller's firmware version block, 32 bytes at 0x10014 (Berlin: 4-byte
// big-endian register address, then a repeated-start read); no controller register is written.
//  1. SE4 pins (GPIO 44 SDA, 45 SCL) in function 1 (qup1_se4), 2 mA, pull-up, as sm8550.dtsi.
//  2. SE4 in GPI mode: GENI IRQs cleared, SE_IRQ_EN 0, SE_GENI_DMA_MODE_EN 1, SE_GSI_EVENT_EN |= DMA_RX/TX, M, S.
//  3. The first GPII of 1-4 (dma-channel-mask 0x1e) whose event ring and both channels are not allocated. Register
//     block = 0xa00000 - 0x10000 (sm6350 layout). Event ring (256 x 16 bytes) allocated, then TX (chid 0, out) and RX
//     (chid 1, in) rings of 64 TREs, scratch pairing them to SE 4 with protocol 3 (I2C), then started. Commands are
//     polled through the context state field; the GPII interrupt is never serviced.
//  4. TX: CONFIG0 (400 kHz from 19.2 MHz: tlow 12, thigh 5, cycle 24, divider 2, packing), GO write to 0x5d with
//     stretch, DMA of the 4 address bytes (IEOT). After its completion event: GO read with LINK on TX and a 32-byte DMA
//     on RX (IEOT). Completion events (type 0x22, code 2 = EOT) are taken from the event ring by polling its RP.
// The ring memory is one physically contiguous buffer, flushed around every hand-over; its physical address goes to the
// GPI unchanged (no IOMapper on this platform). Every result is reported (TOUCH4 line). The channels
// stay started and the buffer is never freed: the GPI may still own it.
volatile uint32_t x910_touch4[12],x910_touch4_ev[8];
volatile uint8_t x910_touch4_rx[32];
static void x910_touch_line4(char *out,unsigned long capacity) {
    int n=snprintf(out,capacity,"TOUCH4 gpii=%u st=%x/%x/%x step=%u err=%x m_irq=%x geni=%x dma=%x/%x phys=%x%08x ev=%x/%x/%x/%x/%x/%x/%x/%x rx=",
      x910_touch4[0],x910_touch4[1],x910_touch4[2],x910_touch4[3],x910_touch4[4],x910_touch4[5],x910_touch4[6],x910_touch4[7],
      x910_touch4[8],x910_touch4[9],x910_touch4[10],x910_touch4[11],
      x910_touch4_ev[0],x910_touch4_ev[1],x910_touch4_ev[2],x910_touch4_ev[3],x910_touch4_ev[4],x910_touch4_ev[5],x910_touch4_ev[6],
      x910_touch4_ev[7]);
    unsigned long used=n>0?(unsigned long)n:0;
    for(unsigned i=0;i<32 && used+3<capacity;++i)used+=(unsigned long)snprintf(out+used,capacity-used,"%02x",x910_touch4_rx[i]);
}
static inline volatile uint32_t &x910_reg(volatile uint32_t *base,uint32_t offset) {return base[offset/4];}
static inline void x910_dsb(void) {__asm__ volatile("dsb sy" ::: "memory");}
// C35 on hardware: the first GPI fetch faulted with an address size fault at the TX ring, so the page tables the SMMU walked were
// not the ones written. The rings and tables are RAM above 4 GiB, where sheng records that the kernel's cache-attribute path
// truncates the page number, and its touch DMA maintains the caches by VA instead. The same here, by VA.
static void x910_dc_civac(const volatile void *start,unsigned long bytes) {
    uint64_t ctr;
    __asm__ volatile("mrs %0, ctr_el0" : "=r"(ctr));
    const uintptr_t line=4u<<((ctr>>16)&15);
    const uintptr_t end=reinterpret_cast<uintptr_t>(start)+bytes;
    for(uintptr_t a=reinterpret_cast<uintptr_t>(start)&~(line-1);a<end;a+=line)__asm__ volatile("dc civac, %0" :: "r"(a) : "memory");
    x910_dsb();
}
// GPI register offsets relative to the GPI block (ee_base = block - 0x10000).
static constexpr uint32_t x910_gpi_ch(uint32_t n,uint32_t k) {return 0x20000-0x10000+0x4000*n+0x80*k;}
static constexpr uint32_t x910_gpi_ch_db(uint32_t n,uint32_t k) {return 0x22000-0x10000+0x4000*n+0x8*k;}
static constexpr uint32_t x910_gpi_ev(uint32_t n) {return 0x21000-0x10000+0x4000*n;}
static constexpr uint32_t x910_gpi_ev_db(uint32_t n) {return 0x22100-0x10000+0x4000*n;}
static constexpr uint32_t x910_gpi_gpii(uint32_t n,uint32_t offset) {return offset-0x10000+0x4000*n;}
static bool x910_gpi_wait_state(volatile uint32_t *gpi,uint32_t context,uint32_t state) {
    for(unsigned t=0;t<25000;++t) {
        if(((x910_reg(gpi,context)>>20)&0xf)==state)return true;
        IODelay(10);
    }
    return false;
}
struct X910Gpi {
    volatile uint32_t *gpi,*se;IOBufferMemoryDescriptor *buffer;uint8_t *memory;uint64_t physical;uint32_t n;unsigned seen;
};
static void x910_gpi_flush(X910Gpi &g) {x910_dc_civac(g.memory,0x4000);}
// Polls the event ring RP until `want` events have arrived (5 x 10 us x 50000 = 0.5 s); records the first four.
static bool x910_gpi_wait_events(X910Gpi &g,unsigned want) {
    for(unsigned t=0;t<50000;++t) {
        uint32_t rp=x910_reg(g.gpi,x910_gpi_ev(g.n)+0x10);
        unsigned have=(rp-(uint32_t)g.physical)/16;
        if(have>g.seen) {
            x910_gpi_flush(g);
            volatile uint32_t *event=reinterpret_cast<volatile uint32_t *>(g.memory);
            while(g.seen<have && g.seen<4) {
                x910_touch4_ev[g.seen*2]=event[g.seen*4+2];x910_touch4_ev[g.seen*2+1]=event[g.seen*4+3];++g.seen;
            }
        }
        if(g.seen>=want)return true;
        IODelay(10);
    }
    return false;
}
// C33 on hardware: all four GPIIs log NON_ALLOCATED_EVT_ACCESS and the channel errors, with the SMMU bypass confirmed. Two things
// still differ from gpi.c: it waits for each command's completion interrupt and clears it before going on (the state field may
// read the new value earlier). Commands are now acknowledged the same way, and the GPII error log and global status are kept
// after each step (GPISTEP line), which shows whether the error comes before or after the doorbell.
volatile uint32_t x910_gpi_step[4][12];   // per attempt: acks that timed out, phys low, then error log/global status pairs
static unsigned x910_gpi_attempt;
static void x910_gpi_mark(volatile uint32_t *gpi,uint32_t n,unsigned step) {
    x910_gpi_step[x910_gpi_attempt][2+step*2]=x910_reg(gpi,x910_gpi_gpii(n,0x23200));
    x910_gpi_step[x910_gpi_attempt][3+step*2]=x910_reg(gpi,x910_gpi_gpii(n,0x23100));
}
static void x910_gpi_ack(volatile uint32_t *gpi,uint32_t n,uint32_t source,uint32_t clear,uint32_t bit) {
    for(unsigned i=0;i<10000;++i) {
        if(x910_reg(gpi,x910_gpi_gpii(n,source))&bit) {
            x910_reg(gpi,x910_gpi_gpii(n,clear))=bit;x910_dsb();
            return;
        }
        IODelay(10);
    }
    x910_gpi_step[x910_gpi_attempt][0]=x910_gpi_step[x910_gpi_attempt][0]+1;
}
static uint32_t x910_touch_stage4_run(X910Gpi &g) {
    volatile uint32_t *gpi=g.gpi,*se=g.se;
    volatile uint32_t *tx=reinterpret_cast<volatile uint32_t *>(g.memory+0x1000);
    volatile uint32_t *rx=reinterpret_cast<volatile uint32_t *>(g.memory+0x1400);
    volatile uint8_t *txbuf=g.memory+0x2000;
    const uint64_t pev=g.physical,ptx=g.physical+0x1000,prx=g.physical+0x1400,ptxbuf=g.physical+0x2000,prxbuf=g.physical+0x2800;
    // 2. SE4 in GPI mode
    x910_reg(se,0x618)=0xffffffff;x910_reg(se,0x648)=0xffffffff;x910_reg(se,0xc44)=0xffffffff;x910_reg(se,0xd44)=0xffffffff;
    x910_reg(se,0xe1c)=0;x910_reg(se,0x258)=1;x910_reg(se,0xe18)=x910_reg(se,0xe18)|0xf;
    x910_touch4[4]=2;x910_touch_report_now();
    // 3. GPII, event ring and channels
    for(uint32_t c=1;c<=4 && !g.n;++c)
        if(!((x910_reg(gpi,x910_gpi_ch(c,0))>>20)&0xf) && !((x910_reg(gpi,x910_gpi_ch(c,1))>>20)&0xf)
            && !((x910_reg(gpi,x910_gpi_ev(c))>>20)&0xf))g.n=c;
    const uint32_t n=g.n;x910_touch4[0]=n;
    if(!n)return 92;
    static const uint32_t masks[][2]={{0x23088,0x4f},{0x230b8,1},{0x23098,3},{0x2309c,1},{0x23108,0xf},{0x23120,0xf},
      {0x23188,0},{0x2318c,0},{0x23400,0},{0x23404,0},{0x23180,1},{0x23200,0}};
    for(auto &m:masks)x910_reg(gpi,x910_gpi_gpii(n,m[0]))=m[1];
    x910_reg(gpi,x910_gpi_gpii(n,0x23010))=0;                                           // EV ALLOCATE, chid 0
    if(!x910_gpi_wait_state(gpi,x910_gpi_ev(n),1))return 93;
    x910_gpi_ack(gpi,n,0x23094,0x230a4,1);
    x910_reg(gpi,x910_gpi_ev(n)+0x0)=16u<<24|1u<<16|2;
    x910_reg(gpi,x910_gpi_ev(n)+0x4)=4096;
    x910_reg(gpi,x910_gpi_ev(n)+0x8)=(uint32_t)pev;x910_reg(gpi,x910_gpi_ev(n)+0xc)=(uint32_t)(pev>>32);
    x910_reg(gpi,x910_gpi_ev_db(n)+4)=(uint32_t)(pev>>32);
    static const uint32_t cleared[]={0x20,0x28,0x2c,0x30,0x34};   // INT_MOD, MSI LSB/MSB, RP_UPDATE LSB/MSB
    for(uint32_t offset:cleared)x910_reg(gpi,x910_gpi_ev(n)+offset)=0;
    x910_gpi_flush(g);
    x910_reg(gpi,x910_gpi_ev_db(n))=(uint32_t)(pev+4096-16);
    x910_gpi_mark(gpi,n,0);
    for(uint32_t k=0;k<2;++k) {
        x910_reg(gpi,x910_gpi_gpii(n,0x23008))=k;                                       // CH ALLOCATE
        if(!x910_gpi_wait_state(gpi,x910_gpi_ch(n,k),1))return 94+k;
        x910_gpi_ack(gpi,n,0x23090,0x230a0,1u<<k);
        uint64_t ring=k?prx:ptx;
        x910_reg(gpi,x910_gpi_ch(n,k)+0x0)=16u<<24|(k?0u:1u)<<3|2;
        x910_reg(gpi,x910_gpi_ch(n,k)+0x4)=1024;
        x910_reg(gpi,x910_gpi_ch(n,k)+0x8)=(uint32_t)ring;x910_reg(gpi,x910_gpi_ch(n,k)+0xc)=(uint32_t)(ring>>32);
        x910_reg(gpi,x910_gpi_ch_db(n,k)+4)=(uint32_t)(ring>>32);
        x910_reg(gpi,x910_gpi_ch(n,k)+0x60)=(1u-k)<<16|3u<<4|4;                           // SCRATCH_0: pair, I2C, SE 4
        x910_reg(gpi,x910_gpi_ch(n,k)+0x64)=0;x910_reg(gpi,x910_gpi_ch(n,k)+0x68)=0;
        x910_reg(gpi,x910_gpi_ch(n,k)+0x6c)=0;x910_reg(gpi,x910_gpi_ch(n,k)+0x5c)=1;     // QOS
    }
    x910_dsb();
    x910_gpi_mark(gpi,n,1);
    for(uint32_t k=0;k<2;++k) {
        x910_reg(gpi,x910_gpi_gpii(n,0x23008))=1u<<24|k;                                 // CH START
        if(!x910_gpi_wait_state(gpi,x910_gpi_ch(n,k),2))return 96+k;
        x910_gpi_ack(gpi,n,0x23090,0x230a0,1u<<k);
    }
    x910_gpi_mark(gpi,n,2);
    x910_touch4[4]=3;x910_touch_report_now();
    // 4. write the register address 0x00010014 (big-endian)
    txbuf[0]=0x00;txbuf[1]=0x01;txbuf[2]=0x00;txbuf[3]=0x14;
    tx[0]=12u|5u<<8|24u<<16|1u<<24|1u<<25;tx[1]=0;tx[2]=2;tx[3]=0x22u<<16|1u;              // CONFIG0, chain
    tx[4]=1u|0x5du<<8|1u<<26;tx[5]=0;tx[6]=4;tx[7]=0x20u<<16|1u;                            // GO write, stretch, chain
    tx[8]=(uint32_t)ptxbuf;tx[9]=(uint32_t)(ptxbuf>>32);tx[10]=4;tx[11]=0x10u<<16|1u<<9;    // DMA, IEOT
    x910_gpi_flush(g);
    x910_gpi_mark(gpi,n,3);
    x910_reg(gpi,x910_gpi_ch_db(n,0))=(uint32_t)(ptx+48);
    bool written=x910_gpi_wait_events(g,1);
    x910_gpi_mark(gpi,n,4);
    x910_touch4[8]=x910_reg(se,0xc40);x910_touch4[9]=x910_reg(se,0xd40);
    if(!written)return 98;
    if(((x910_touch4_ev[0]>>24)&0xff)!=2)return 88;
    x910_touch4[4]=4;x910_touch_report_now();
    // read 32 bytes: GO read with LINK on TX, DMA on RX
    rx[0]=(uint32_t)prxbuf;rx[1]=(uint32_t)(prxbuf>>32);rx[2]=32;rx[3]=0x10u<<16|1u<<9;
    tx[12]=2u|0x5du<<8;tx[13]=0;tx[14]=32;tx[15]=0x20u<<16|1u<<11;
    x910_gpi_flush(g);
    x910_reg(gpi,x910_gpi_ch_db(n,1))=(uint32_t)(prx+16);
    x910_reg(gpi,x910_gpi_ch_db(n,0))=(uint32_t)(ptx+64);
    bool read=x910_gpi_wait_events(g,2);
    x910_gpi_flush(g);
    for(unsigned i=0;i<32;++i)x910_touch4_rx[i]=g.memory[0x2800+i];
    return read?5:99;
}
// x910-touch-probe=5: C29 reset the device on the first GPI doorbell (the report stopped at step 3, channels started):
// the GPI masters through the apps SMMU (0x15000000, stream 0xb6 in sm8550.dtsi), whose sCR0.USFCFG faults unmatched
// streams. C30/C31 gave the stream a bypass group of their own but left the context bank's CBA2R.VA64 clear, so the
// 0xa_xxxx_xxxx ring addresses were not reachable and the TX channel failed on its first fetch. The stream now goes through
// sheng's SmmuBypass.h (pinned sheng tree, same SM8550 apps SMMU, validated on hardware for its touch DMA): the last context
// bank as a shared bypass bank (SCTLR 0, CBAR S1-trans/S2-bypass, CBA2R.VA64), S2CR TRANSLATE to it before SMR, only a free
// group, existing mappings never changed, the DMA range checked against IDR2's widths, every write read back.
// 27 NOTE (uncertain): on iPadOS 27 the X910 ShengUfs fork (drivers/ShengUfs/SmmuTakeover.h) adopts the firmware's UFS mapping
// without writes and the gpu1 kits (sheng-gpu-smmu) program GPU streams; the SMMU line below (slot, bank, reuse, err) must be
// read on the first 27 run to confirm that the shared bypass bank is still free or already a bypass bank (err 4 otherwise).
volatile uint32_t x910_smmu[16];   // scr0, id0, id1, id2, slot, bank, reuse, bank_ready, error, s2cr, smr, cba2r, pages, FSR, FAR, SCTLR
static const char *const x910_smmu_errors[]={"SMMU AArch64 stage 1 unsupported","DMA exceeds SMMU address width",
  "unsupported SMMU geometry","conflicting stream mapping","reserved context bank is not a bypass bank",
  "no free stream-match group","SMMU bypass bank readback","SMMU stream context readback","SMMU stream mapping readback"};
static void x910_smmu_line(char *out,unsigned long capacity) {
    snprintf(out,capacity,"SMMU scr0=%x id0=%x id1=%x id2=%x slot=%d bank=%u reuse=%u ready=%u err=%d s2cr=%x smr=%x cba2r=%x pages=%u fsr=%x far=%x sctlr=%x",
      x910_smmu[0],x910_smmu[1],x910_smmu[2],x910_smmu[3],(int)x910_smmu[4],x910_smmu[5],x910_smmu[6],x910_smmu[7],
      (int)x910_smmu[8],x910_smmu[9],x910_smmu[10],x910_smmu[11],x910_smmu[12],x910_smmu[13],x910_smmu[14],x910_smmu[15]);
}
static uint32_t x910_smmu_rd(void *ctx,unsigned offset) {return static_cast<volatile uint32_t *>(ctx)[offset/4];}
static void x910_smmu_wr(void *ctx,unsigned offset,uint32_t value) {
    static_cast<volatile uint32_t *>(ctx)[offset/4]=value;__asm__ volatile("dsb sy" ::: "memory");
}
// Returns true when the stream reaches [dma, dma+bytes) untranslated (already mapped to the bypass bank, or now).
// C38 on hardware: the GPI itself runs (TRE fetched, event written), and the DMA TRE completes with UNEXP_ERR and status 4, TX_SBE,
// followed by a device reset as with the unmatched stream of C29. The data moves through the SE's own DMA master, the QUP wrapper's
// stream 0xa3 (sm8550.dtsi, Samsung's DT; Linux maps the buffers on the wrapper; sheng's touch DMA uses it too), so both streams
// need a group.
static bool x910_smmu_bypass_stream(uint16_t sid,uint64_t dma,uint64_t bytes) {
    X910Mmio smmu={};
    x910_smmu[8]=0xffffffff;
    if(!x910_mmio_open(smmu,0x15000000,0x100000)) {x910_smmu[8]=90;return false;}
    void *ctx=const_cast<uint32_t *>(smmu.base);
    x910_smmu[0]=x910_smmu_rd(ctx,0);x910_smmu[1]=x910_smmu_rd(ctx,0x20);x910_smmu[2]=x910_smmu_rd(ctx,0x24);
    x910_smmu[3]=x910_smmu_rd(ctx,0x28);
    struct smmu_io io={ctx,x910_smmu_rd,x910_smmu_wr};
    struct smmu_plan plan=smmu_plan_bypass(&io,sid,dma,bytes);
    x910_smmu[12]=plan.pages;x910_smmu[4]=plan.slot;x910_smmu[5]=plan.bank;x910_smmu[6]=(uint32_t)plan.reuse;x910_smmu[7]=(uint32_t)plan.bank_ready;
    const char *error=smmu_configure_bypass(&io,&plan,sid);
    if(error) {
        x910_smmu[8]=100;
        for(unsigned i=0;i<sizeof(x910_smmu_errors)/sizeof(x910_smmu_errors[0]);++i)
            if(!strcmp(error,x910_smmu_errors[i]))x910_smmu[8]=i;
    } else {
        x910_smmu[8]=0;
    }
    if(plan.slot<128) {x910_smmu[9]=x910_smmu_rd(ctx,0xc00+4*plan.slot);x910_smmu[10]=x910_smmu_rd(ctx,0x800+4*plan.slot);}
    x910_smmu[11]=x910_smmu_rd(ctx,0x1800+4*plan.bank);
    x910_mmio_close(smmu);
    return !error;
}
// C34 on hardware: the GPII error log stays clear through every command and appears with the first TX doorbell, and XNU has no
// memory below 4 GiB to give (the allocation fails). Linux never shows this engine a 36-bit ring: dma-iommu hands out low IOVAs,
// and Samsung's DT sets the pool at 0x100000. So the bypass bank from above now translates: 4 KiB granule, 36-bit input (the
// IDR2 IAS/UBS/OAS here), three levels, the rings at IOVA 0x100000 up, normal non-cacheable as the buffers are flushed by hand.
// Register fields: arm-smmu.h and the VMSAv8 format (facts of the architecture). FSR/FAR are kept for the report.
// (Kept unchanged from 17: with one attempt only, the pass-through path is the one that runs; this one is reachable only if the
// attempt loop below is widened again.)
static bool x910_smmu_bypass_gpi(uint64_t dma,uint64_t bytes) {
    return x910_smmu_bypass_stream(0xb6,dma,bytes) && x910_smmu_bypass_stream(0xa3,dma,bytes);
}
static IOBufferMemoryDescriptor *x910_smmu_tables;
static bool x910_smmu_translate_gpi(uint64_t iova,uint64_t physical,uint64_t bytes) {
    X910Mmio smmu={};
    if(!x910_mmio_open(smmu,0x15000000,0x100000))return false;
    volatile uint32_t *cb=smmu.base+(x910_smmu[12]+x910_smmu[5])*1024;
    const bool first=!x910_smmu_tables;
    if(first) {
        x910_smmu_tables=IOBufferMemoryDescriptor::inTaskWithPhysicalMask(kernel_task,
          (IOOptionBits)kIODirectionInOut|(IOOptionBits)kIOMemoryPhysicallyContiguous,0x3000,0x0000000ffffff000ULL);
        if(!x910_smmu_tables || x910_smmu_tables->prepare()!=kIOReturnSuccess) {x910_mmio_close(smmu);return false;}
        bzero(x910_smmu_tables->getBytesNoCopy(),0x3000);
    }
    volatile uint64_t *t=static_cast<volatile uint64_t *>(x910_smmu_tables->getBytesNoCopy());
    const uint64_t tables=x910_smmu_tables->getPhysicalSegment(0,nullptr,kIOMemoryMapperNone);
    t[0]=(tables+0x1000)|3;t[512+((iova>>21)&511)]=(tables+0x2000)|3;
    for(uint64_t o=0;o<bytes;o+=0x1000)t[1024+(((iova+o)>>12)&511)]=(physical+o)|1u<<10|2u<<8|1u<<6|3;   // AF, outer, RW, page
    x910_dc_civac(t,0x3000);
    if(first) {
        cb[0x0/4]=0;x910_dsb();
        cb[0x10/4]=7u<<15|1;                                // TCR2: SEP upstream, 36-bit PA
        cb[0x20/4]=(uint32_t)tables;cb[0x24/4]=(uint32_t)(tables>>32);
        cb[0x30/4]=2u<<30|1u<<23|28;                        // TCR: TG1 4K, EPD1, T0SZ 28; walks non-cacheable
        cb[0x34/4]=0;cb[0x38/4]=0x44;                       // ASID 0; MAIR attr 0 normal non-cacheable
        cb[0x58/4]=0xffffffff;x910_dsb();
        cb[0x0/4]=7;x910_dsb();                             // AFE, TRE, M
    } else {
        cb[0x610/4]=0;x910_dsb();
        cb[0x7f0/4]=0;
        for(unsigned i=0;i<1000 && (cb[0x7f4/4]&1);++i)IODelay(10);
    }
    x910_smmu[15]=cb[0x0/4];
    x910_mmio_close(smmu);
    return x910_smmu[15]==7;
}
static void x910_smmu_fault_read(void) {
    X910Mmio smmu={};
    if(!x910_mmio_open(smmu,0x15000000,0x100000))return;
    volatile uint32_t *cb=smmu.base+(x910_smmu[12]+x910_smmu[5])*1024;
    x910_smmu[13]=cb[0x58/4];x910_smmu[14]=cb[0x60/4];
    cb[0x58/4]=x910_smmu[13];x910_dsb();
    x910_mmio_close(smmu);
}
// C30 on hardware: with the SMMU bypass the device no longer resets, but the TX channel goes to state 0xf (error) with
// GPII error log 0x04006010 and no event. After stage 4 the full GPII state is kept for the report: both channel
// contexts and the event ring context (0x00-0x34), the GPII interrupt status words, the SE4 GENI/DMA/GSI registers and
// the first TX ring entries as written (GPIDUMP lines).
volatile uint32_t x910_gpi_dump[72];
volatile uint32_t x910_gpii_try[4][4];   // per attempt: GPII, step, error log, TX context 0
static void x910_gpi_dump_take(volatile uint32_t *gpi,volatile uint32_t *se,uint32_t n,const uint8_t *memory) {
    unsigned i=0;
    for(uint32_t k=0;k<2;++k)for(uint32_t o=0;o<0x38;o+=4)x910_gpi_dump[i++]=x910_reg(gpi,x910_gpi_ch(n,k)+o);
    for(uint32_t o=0;o<0x38;o+=4)x910_gpi_dump[i++]=x910_reg(gpi,x910_gpi_ev(n)+o);
    static const uint32_t gpii[]={0x23080,0x23090,0x23094,0x23100,0x23118,0x23200,0x23088,0x23098};
    for(uint32_t o:gpii)x910_gpi_dump[i++]=x910_reg(gpi,x910_gpi_gpii(n,o));
    static const uint32_t ser[]={0x40,0x610,0x640,0x258,0xe18,0xe1c,0xc40,0xd40,0x68,0x64,0xe24,0x48};
    for(uint32_t o:ser)x910_gpi_dump[i++]=x910_reg(se,o);
    const volatile uint32_t *tx=reinterpret_cast<const volatile uint32_t *>(memory+0x1000);
    for(unsigned w=0;w<6 && i<72;++w)x910_gpi_dump[i++]=tx[w];
    const volatile uint32_t *event=reinterpret_cast<const volatile uint32_t *>(memory);
    for(unsigned w=0;w<4 && i<72;++w)x910_gpi_dump[i++]=event[w];
}
static void x910_gpi_dump_line(char *out,unsigned long capacity) {
    int head=snprintf(out,capacity,"GPITRY %u:%u:%x:%x %u:%u:%x:%x %u:%u:%x:%x %u:%u:%x:%x\n",
      x910_gpii_try[0][0],x910_gpii_try[0][1],x910_gpii_try[0][2],x910_gpii_try[0][3],
      x910_gpii_try[1][0],x910_gpii_try[1][1],x910_gpii_try[1][2],x910_gpii_try[1][3],
      x910_gpii_try[2][0],x910_gpii_try[2][1],x910_gpii_try[2][2],x910_gpii_try[2][3],
      x910_gpii_try[3][0],x910_gpii_try[3][1],x910_gpii_try[3][2],x910_gpii_try[3][3]);
    unsigned long used=head>0?(unsigned long)head:0;
    for(unsigned a=0;a<4 && used+120<capacity;++a) {
        int n=snprintf(out+used,capacity-used,"GPISTEP %u %x",x910_gpi_step[a][0],x910_gpi_step[a][1]);
        if(n<=0)break;
        used+=(unsigned long)n;
        for(unsigned i=0;i<5 && used+24<capacity;++i)
            used+=(unsigned long)snprintf(out+used,capacity-used," %x/%x",x910_gpi_step[a][2+i*2],x910_gpi_step[a][3+i*2]);
        out[used++]='\n';out[used]=0;
    }
    for(unsigned i=0;i<72 && used+10<capacity;++i) {
        int n=snprintf(out+used,capacity-used,"%s%x",i%14==0?(i?"\nGPIDUMP ":"GPIDUMP "):" ",x910_gpi_dump[i]);
        if(n<=0)break;
        used+=(unsigned long)n;
    }
}
// C36/C37 on hardware: the first event arrives (transfer complete, code 0x10 UNEXP_ERR, status 4, TX channel), the SE's command stays
// active, and the device resets within seconds with the channels left as they are. So the whole state is reported at once,
// and the failed transfer is then stopped: channels stopped and reset (gpi_terminate_all), the SE's command cancelled, or aborted
// if the cancel is not acknowledged (geni-se.h). Each step is reported first, so the last GPIDOWN stage names what preceded a reset.
volatile uint32_t x910_gpi_down[5];   // stage, TX context, RX context, GENI status, M IRQ status
static void x910_gpi_stop(volatile uint32_t *gpi,volatile uint32_t *se,uint32_t n) {
    auto mark=[&](uint32_t stage) {
        x910_gpi_down[0]=stage;x910_gpi_down[1]=x910_reg(gpi,x910_gpi_ch(n,0));x910_gpi_down[2]=x910_reg(gpi,x910_gpi_ch(n,1));
        x910_gpi_down[3]=x910_reg(se,0x40);x910_gpi_down[4]=x910_reg(se,0x610);
        x910_touch_report_now();
    };
    mark(1);
    for(uint32_t k=0;k<2;++k) {
        x910_reg(gpi,x910_gpi_gpii(n,0x23008))=2u<<24|k;x910_dsb();                       // CH STOP
        x910_gpi_wait_state(gpi,x910_gpi_ch(n,k),3);
    }
    mark(2);
    for(uint32_t k=0;k<2;++k) {
        x910_reg(gpi,x910_gpi_gpii(n,0x23008))=9u<<24|k;x910_dsb();                       // CH RESET
        x910_gpi_wait_state(gpi,x910_gpi_ch(n,k),1);
    }
    mark(3);
    x910_reg(se,0x604)=1u<<2;x910_dsb();                                                  // M_GENI_CMD_CANCEL
    bool cancelled=false;
    for(unsigned t=0;t<10000 && !cancelled;++t) {cancelled=(x910_reg(se,0x610)&(1u<<4))!=0;if(!cancelled)IODelay(10);}
    mark(cancelled?4:5);
    if(!cancelled) {
        x910_reg(se,0x604)=1u<<1;x910_dsb();                                              // M_GENI_CMD_ABORT
        for(unsigned t=0;t<10000 && !(x910_reg(se,0x610)&(1u<<5));++t)IODelay(10);
        mark(6);
    }
    x910_reg(se,0x618)=0xffffffff;x910_dsb();
    mark(7);
}
// C39 on hardware: the first read returned the firmware identity (BERLIN, patch PID 6936). Stage 6 keeps the bus and polls the
// controller, with raw contacts in the report (TOUCH6 line). Own code over the protocol's facts:
// IC_INFO at 0x10070 (little-endian length first, then the touch data address, its header and point lengths), a sum-of-bytes
// checksum, GPIO 25 low while an event is pending, the status byte cleared by a write after each event. PID 6936 reports 8-byte
// points in IC_INFO but sends Samsung's 16-byte records (low 2 bits of byte 0: event, 0 = coordinate; next 4: id; top 2: action,
// 3 = release; x and y 12 bits in bytes 1-3), and needs short reads: 26 bytes first, as the Ubuntu port found, 32 at most here.
struct X910Bus {X910Gpi g;uint32_t txw,rxw,evr,evw;volatile uint32_t *pin25;};
static X910Bus x910_bus;
static thread_call_t x910_touch6_call;
volatile uint32_t x910_touch6[10];    // stage, touch address, head length, point length, IC_INFO length, ok frames, bad, last code, pending polls, down mask
volatile int32_t x910_touch6_pos[7];  // last x, y, id, min x, max x, min y, max y
volatile uint8_t x910_touch6_raw[26];
// 27: the consumer (sheng NativeHidInput, source API) registers here; called from the thread that published, after the seqlock
// closes (same contract as sheng package/TouchProbe.cpp native_touch_set_sink / publish).
static void (*x910_touch_sink)(void *);
static void *x910_touch_sink_context;
extern "C" void native_touch_set_sink(void (*sink)(void *),void *context) {
    x910_touch_sink_context=context;__atomic_store_n(&x910_touch_sink,sink,__ATOMIC_RELEASE);
}
// The contacts as sheng's NativeHidInput reads them: a seqlock over the fingers down, in its axis units (30480 long, 20320 short).
// Screen axes, default landscape (camera up, charging port right): X = raw y, Y = 1847 - raw x (C40 on hardware; the same as the
// Ubuntu port's swapped-x-y + inverted-x).
static int32_t x910_touch6_x[16],x910_touch6_y[16];
static void x910_touch6_publish(void) {
    native_touch_seq=native_touch_seq+1;
    __asm__ volatile("dmb ish" ::: "memory");
    uint32_t count=0;
    for(uint32_t id=0;id<16 && count<10;++id) {
        if(!(x910_touch6[9]&(1u<<id)))continue;
        const int32_t x=x910_touch6_x[id]>1847?1847:x910_touch6_x[id],y=x910_touch6_y[id]>2959?2959:x910_touch6_y[id];
        native_touch_ids[count]=(int)id;
        native_touch_xs[count]=y*30480/2960;
        native_touch_ys[count]=(1847-x)*20320/1848;
        ++count;
    }
    native_touch_count=count;
    __asm__ volatile("dmb ish" ::: "memory");
    native_touch_seq=native_touch_seq+1;
    // 27: NativeHidInput sends a report only when told (it no longer polls the seqlock).
    if(void (*sink)(void *)=__atomic_load_n(&x910_touch_sink,__ATOMIC_ACQUIRE)) {
        x910_touch_sink_calls=x910_touch_sink_calls+1;
        sink(x910_touch_sink_context);
    }
}
// Frame read gaps while a finger is down (a frame read to the next one): under 3 ms, 3-6, 6-10, 10 ms or more; and the poll periods in us
// (finger down or lifted < 250 ms ago, idle panel).
static volatile uint32_t x910_touch_gap[4];
static uint32_t x910_touch_poll_us[2]={1000,4000};
static void x910_touch_line6(char *out,unsigned long capacity) {
    int head=snprintf(out,capacity,"TOUCH6 st=%u addr=%x head=%u pt=%u info=%u ok=%u bad=%u code=%x polls=%u down=%x last=%d,%d id=%d ext=%d-%d,%d-%d hid=%u/%u sink=%u gap=%u/%u/%u/%u poll=%u/%u raw=",
      x910_touch6[0],x910_touch6[1],x910_touch6[2],x910_touch6[3],x910_touch6[4],x910_touch6[5],x910_touch6[6],x910_touch6[7],x910_touch6[8],x910_touch6[9],
      x910_touch6_pos[0],x910_touch6_pos[1],x910_touch6_pos[2],x910_touch6_pos[3],x910_touch6_pos[4],x910_touch6_pos[5],x910_touch6_pos[6],
      native_hid_stage,native_touch_hid_reports,x910_touch_sink_calls,x910_touch_gap[0],x910_touch_gap[1],x910_touch_gap[2],x910_touch_gap[3],
      x910_touch_poll_us[0],x910_touch_poll_us[1]);
    unsigned long used=head>0?(unsigned long)head:0;
    for(unsigned i=0;i<26 && used+3<capacity;++i)used+=(unsigned long)snprintf(out+used,capacity-used,"%02x",x910_touch6_raw[i]);
}
static void x910_bus_tx(X910Bus &b,uint32_t w0,uint32_t w1,uint32_t w2,uint32_t w3) {
    volatile uint32_t *t=reinterpret_cast<volatile uint32_t *>(b.g.memory+0x1000+b.txw*16);
    t[0]=w0;t[1]=w1;t[2]=w2;t[3]=w3;b.txw=(b.txw+1)%64;
}
static void x910_bus_tx_db(X910Bus &b) {x910_reg(b.g.gpi,x910_gpi_ch_db(b.g.n,0))=(uint32_t)(b.g.physical+0x1000+b.txw*16);}
// One event per call: code 2 (EOT) of type 0x22 is success. The ring's write pointer is advanced for every event consumed.
static bool x910_bus_event(X910Bus &b) {
    for(unsigned t=0;t<50000;++t) {
        const uint32_t head=(x910_reg(b.g.gpi,x910_gpi_ev(b.g.n)+0x10)-(uint32_t)b.g.physical)/16;
        if(head!=b.evr) {
            x910_gpi_flush(b.g);
            const volatile uint32_t *event=reinterpret_cast<const volatile uint32_t *>(b.g.memory+b.evr*16);
            const uint32_t status=event[2],type=event[3];
            b.evr=(b.evr+1)%256;b.evw=(b.evw+1)%256;
            x910_reg(b.g.gpi,x910_gpi_ev_db(b.g.n))=(uint32_t)(b.g.physical+b.evw*16);
            x910_touch6[7]=status>>24;
            return (status>>24)==2 && ((type>>16)&0xff)==0x22;
        }
        IODelay(10);
    }
    x910_touch6[7]=0xfe;
    return false;
}
static void x910_bus_address(X910Bus &b,uint32_t address,uint32_t extra) {
    volatile uint8_t *txbuf=b.g.memory+0x2000;
    txbuf[0]=(uint8_t)(address>>24);txbuf[1]=(uint8_t)(address>>16);txbuf[2]=(uint8_t)(address>>8);txbuf[3]=(uint8_t)address;
    const uint64_t ptxbuf=b.g.physical+0x2000;
    x910_bus_tx(b,12u|5u<<8|24u<<16|1u<<24|1u<<25,0,2,0x22u<<16|1u);                       // CONFIG0, chain
    x910_bus_tx(b,1u|0x5du<<8|(extra?0u:1u<<26),0,4+extra,0x20u<<16|1u);                   // GO write, stretch before a read, chain
    x910_bus_tx(b,(uint32_t)ptxbuf,(uint32_t)(ptxbuf>>32),4+extra,0x10u<<16|1u<<9);        // DMA, IEOT
}
static bool x910_bus_read(X910Bus &b,uint32_t address,uint8_t *out,uint32_t bytes) {
    while(bytes) {
        const uint32_t part=bytes>32?32:bytes;
        x910_bus_address(b,address,0);
        x910_gpi_flush(b.g);x910_bus_tx_db(b);
        if(!x910_bus_event(b))return false;
        const uint64_t prxbuf=b.g.physical+0x2800;
        volatile uint32_t *rx=reinterpret_cast<volatile uint32_t *>(b.g.memory+0x1400+b.rxw*16);
        rx[0]=(uint32_t)prxbuf;rx[1]=(uint32_t)(prxbuf>>32);rx[2]=part;rx[3]=0x10u<<16|1u<<9;
        b.rxw=(b.rxw+1)%64;
        x910_bus_tx(b,2u|0x5du<<8,0,part,0x20u<<16|1u<<11);                                 // GO read, link
        x910_gpi_flush(b.g);
        x910_reg(b.g.gpi,x910_gpi_ch_db(b.g.n,1))=(uint32_t)(b.g.physical+0x1400+b.rxw*16);
        x910_bus_tx_db(b);
        if(!x910_bus_event(b))return false;
        x910_gpi_flush(b.g);
        for(uint32_t i=0;i<part;++i)out[i]=b.g.memory[0x2800+i];
        out+=part;address+=part;bytes-=part;
    }
    return true;
}
static bool x910_bus_write_byte(X910Bus &b,uint32_t address,uint8_t value) {
    b.g.memory[0x2004]=value;
    x910_bus_address(b,address,1);
    x910_gpi_flush(b.g);x910_bus_tx_db(b);
    return x910_bus_event(b);
}
static bool x910_touch_sum(const uint8_t *data,uint32_t bytes) {
    uint32_t sum=0;
    for(uint32_t i=0;i+2<bytes;++i)sum+=data[i];
    return (uint16_t)sum==(uint16_t)(data[bytes-2]|data[bytes-1]<<8);
}
static uint32_t x910_touch_le16(const uint8_t *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8;}
// Returns the stage to stop at, or 0 when the touch data address and layout are known.
static uint32_t x910_touch6_info(X910Bus &b) {
    static uint8_t info[1024];uint8_t length[2];
    if(!x910_bus_read(b,0x10070,length,2))return 91;
    const uint32_t bytes=x910_touch_le16(length);
    x910_touch6[4]=bytes;
    if(bytes<84 || bytes>=sizeof(info))return 92;
    if(!x910_bus_read(b,0x10070,info,bytes))return 93;
    if(!x910_touch_sum(info,bytes))return 94;
    uint32_t offset=2+16+10+4;                                                              // length, version, feature, four counts
    for(unsigned list=0;list<5;++list) {
        if(offset>=bytes)return 95;
        offset+=1+2u*info[offset];                                                          // five counted lists of 16-bit parameters
    }
    if(offset+52>bytes)return 95;
    x910_touch6[1]=x910_touch_le16(info+offset+44)|x910_touch_le16(info+offset+46)<<16;
    x910_touch6[2]=x910_touch_le16(info+offset+48);
    uint32_t point=x910_touch_le16(info+offset+50);
    if(point==8 && x910_touch4_rx[10]=='6' && x910_touch4_rx[11]=='9' && x910_touch4_rx[12]=='3' && x910_touch4_rx[13]=='6')point=16;
    x910_touch6[3]=point;
    if(!x910_touch6[1] || x910_touch6[2]!=8 || point!=16)return 96;
    return 0;
}
// Header 8, one record 16, checksum 2 in the first read; further records follow, with the checksum after the last.
static bool x910_touch6_event(X910Bus &b) {
    static uint8_t event[8+160+2];
    const uint32_t address=x910_touch6[1];
    if(!x910_bus_read(b,address,event,26))return false;
    for(unsigned i=0;i<26;++i)x910_touch6_raw[i]=event[i];
    if(!event[0])return true;
    if(!x910_touch_sum(event,8)) {
        x910_touch6[6]=x910_touch6[6]+1;
    } else if(event[0]&0x80) {
        const uint32_t count=event[2]&15;
        if(count>10) {
            x910_touch6[6]=x910_touch6[6]+1;
        } else {
            if(count>1 && !x910_bus_read(b,address+8+18,event+8+18,(count-1)*16))return false;
            if(count && !x910_touch_sum(event+8,count*16+2)) {
                x910_touch6[6]=x910_touch6[6]+1;
            } else {
                x910_touch6[5]=x910_touch6[5]+1;
                if(!count)x910_touch6[9]=0;
                for(uint32_t c=0;c<count;++c) {
                    const uint8_t *r=event+8+c*16;
                    if(r[0]&3)continue;
                    const uint32_t id=(r[0]>>2)&15;
                    if((r[0]>>6)==3) {x910_touch6[9]=x910_touch6[9]&~(1u<<id);continue;}
                    const int32_t x=r[1]<<4|r[3]>>4,y=r[2]<<4|(r[3]&15);
                    x910_touch6[9]=x910_touch6[9]|1u<<id;
                    x910_touch6_x[id]=x;x910_touch6_y[id]=y;
                    x910_touch6_pos[0]=x;x910_touch6_pos[1]=y;x910_touch6_pos[2]=(int32_t)id;
                    if(x<x910_touch6_pos[3])x910_touch6_pos[3]=x;
                    if(x>x910_touch6_pos[4])x910_touch6_pos[4]=x;
                    if(y<x910_touch6_pos[5])x910_touch6_pos[5]=y;
                    if(y>x910_touch6_pos[6])x910_touch6_pos[6]=y;
                }
                x910_touch6_publish();
            }
        }
    }
    return x910_bus_write_byte(b,address,0);
}
// touch2: the panel is polled every 1 ms while a finger is down (or lifted less than 250 ms ago) and every 4 ms when idle, each period
// counted from the start of the previous poll and with no timer leeway. The 17 loop waited 5 ms after each read (plus the ~2 ms I2C
// read at 400 kHz, plus timer coalescing), so a frame reached UIKit 0-7 ms after the controller produced it and the time between two
// HID reports, which UIKit's and SpringBoard's velocities divide by, jittered by the same amount: short swipes got velocity spikes.
// Boot args x910-touch-poll-us (default 1000) and x910-touch-idle-us (default 4000), 250..20000 each; 5000/5000 is about the old loop.
static uint64_t x910_touch6_last_frame,x910_touch6_last_report,x910_touch6_period[2],x910_touch6_ms[4];
static void x910_touch6_tick(thread_call_param_t,thread_call_param_t) {
    X910Bus &b=x910_bus;
    if(x910_touch6[0]==1) {
        const uint32_t stop=x910_touch6_info(b);
        x910_touch6[0]=stop?stop:3;
        x910_touch_report_now();
        if(stop)return;
    }
    const uint64_t now=mach_absolute_time();
    if(!(b.pin25[1]&1)) {
        x910_touch6[8]=x910_touch6[8]+1;
        const uint32_t frames=x910_touch6[5],down=x910_touch6[9];
        if(!x910_touch6_event(b)) {x910_touch6[0]=97;x910_touch_report_now();return;}
        if(x910_touch6[5]!=frames) {   // a checked frame was read
            if(down && x910_touch6[9] && x910_touch6_last_frame) {
                const uint64_t gap=now-x910_touch6_last_frame;
                const unsigned bin=gap<x910_touch6_ms[1]?0:gap<x910_touch6_ms[2]?1:gap<x910_touch6_ms[3]?2:3;
                x910_touch_gap[bin]=x910_touch_gap[bin]+1;
            }
            x910_touch6_last_frame=now;
        }
    }
    // 27: the report text is rebuilt about once a second, not on every event: the 17 lesson of C41 was that a save per event replaced
    // the whole report; here it only costs a snprintf of a few hundred bytes.
    if(now-x910_touch6_last_report>=1000*x910_touch6_ms[0]) {x910_touch6_last_report=now;x910_touch_report_now();}
    const bool active=x910_touch6[9] || now-x910_touch6_last_frame<250*x910_touch6_ms[0];
    thread_call_enter_delayed_with_leeway(x910_touch6_call,nullptr,now+x910_touch6_period[active?0:1],0,
        THREAD_CALL_DELAY_SYS_CRITICAL|THREAD_CALL_DELAY_LEEWAY);
}
static bool x910_touch6_start(const X910Gpi &g) {
    static X910Mmio pin25;
    if(!x910_mmio_open(pin25,0x0f119000))return false;
    x910_touch6_call=thread_call_allocate(x910_touch6_tick,nullptr);
    if(!x910_touch6_call) {x910_mmio_close(pin25);return false;}
    // Where stage 4 left the rings: four TX and one RX element used, two events consumed, event WP at the last element.
    x910_bus.g=g;x910_bus.txw=4;x910_bus.rxw=1;x910_bus.evr=2;x910_bus.evw=255;x910_bus.pin25=pin25.base;
    x910_touch6_pos[3]=0x7fffffff;x910_touch6_pos[4]=-1;x910_touch6_pos[5]=0x7fffffff;x910_touch6_pos[6]=-1;
    PE_parse_boot_argn("x910-touch-poll-us",&x910_touch_poll_us[0],sizeof(x910_touch_poll_us[0]));
    PE_parse_boot_argn("x910-touch-idle-us",&x910_touch_poll_us[1],sizeof(x910_touch_poll_us[1]));
    for(unsigned i=0;i<2;++i) {
        if(x910_touch_poll_us[i]<250)x910_touch_poll_us[i]=250;
        if(x910_touch_poll_us[i]>20000)x910_touch_poll_us[i]=20000;
        nanoseconds_to_absolutetime((uint64_t)x910_touch_poll_us[i]*NSEC_PER_USEC,&x910_touch6_period[i]);
    }
    static const uint32_t ms[4]={1,3,6,10};
    for(unsigned i=0;i<4;++i)nanoseconds_to_absolutetime((uint64_t)ms[i]*NSEC_PER_MSEC,&x910_touch6_ms[i]);
    x910_touch6[0]=1;
    thread_call_enter(x910_touch6_call);
    return true;
}
static void x910_touch_stage4(unsigned level) {
    X910Mmio pin44={},pin45={},se={},gpi={};
    x910_touch4[4]=1;
    if(x910_mmio_open(pin44,0x0f12c000) && x910_mmio_open(pin45,0x0f12d000) && x910_mmio_open(se,0x00a90000,0x4000)
        && x910_mmio_open(gpi,0x00a00000,0x60000)) {
        // C31: GPII 1 rejected the first doorbell (NON_ALLOCATED_EVT_ACCESS, TX RP never moved) with everything else in
        // place. Each failed GPII keeps its channels and buffer, and the next free one is tried, up to four attempts.
        pin44.base[0]=0x7;pin45.base[0]=0x7;                                                   // 1. pins
        // C36 on hardware: with the caches maintained by VA the pass-through attempt reached the SE (GENI status 0x41, first time),
        // and the device reset on the doorbell of the second attempt, the low-IOVA one, with that command still active. One attempt
        // only until the first transfer is understood.
        for(unsigned attempt=0;attempt<1;++attempt) {
            IOBufferMemoryDescriptor *buffer=IOBufferMemoryDescriptor::inTaskWithPhysicalMask(kernel_task,
              (IOOptionBits)kIODirectionInOut|(IOOptionBits)kIOMemoryPhysicallyContiguous,0x4000,0x0000000ffffff000ULL);
            x910_gpi_attempt=attempt;
            if(!buffer || buffer->prepare()!=kIOReturnSuccess) {OSSafeReleaseNULL(buffer);x910_touch4[4]=91;break;}
            // First the pass-through bank, as sheng's touch DMA; only if that fails the same transfer through the low IOVAs.
            const uint64_t physical=buffer->getPhysicalSegment(0,nullptr,kIOMemoryMapperNone),iova=0x100000;
            X910Gpi g={gpi.base,se.base,buffer,static_cast<uint8_t *>(buffer->getBytesNoCopy()),attempt?iova:physical,0,0};
            x910_touch4[10]=(uint32_t)(physical>>32);x910_touch4[11]=(uint32_t)physical;
            x910_gpi_step[attempt][1]=(uint32_t)physical;
            bzero(g.memory,0x4000);
            for(unsigned e=0;e<8;++e)x910_touch4_ev[e]=0;
            if(level>=5 && (attempt?!x910_smmu_translate_gpi(iova,physical,0x4000):!x910_smmu_bypass_gpi(physical,0x4000))) {
                x910_touch4[4]=86;x910_touch_report_now();break;
            }
            x910_touch4[4]=x910_touch_stage4_run(g);
            x910_smmu_fault_read();
            if(g.n) {
                x910_touch4[1]=x910_reg(gpi.base,x910_gpi_ch(g.n,0));x910_touch4[2]=x910_reg(gpi.base,x910_gpi_ch(g.n,1));
                x910_touch4[3]=x910_reg(gpi.base,x910_gpi_ev(g.n));x910_touch4[5]=x910_reg(gpi.base,x910_gpi_gpii(g.n,0x23200));
                x910_gpi_flush(g);x910_gpi_dump_take(gpi.base,se.base,g.n,g.memory);
                x910_touch_report_now();
            }
            x910_touch4[6]=x910_reg(se.base,0x610);x910_touch4[7]=x910_reg(se.base,0x40);
            x910_gpii_try[attempt][0]=g.n;x910_gpii_try[attempt][1]=x910_touch4[4];
            x910_gpii_try[attempt][2]=x910_touch4[5];x910_gpii_try[attempt][3]=x910_touch4[1];
            x910_touch_report_now();
            if(g.n && x910_touch4[4]!=5)x910_gpi_stop(gpi.base,se.base,g.n);
            // The channels, rings and both register windows stay with the polling stage.
            if(x910_touch4[4]==5 && x910_touch6_start(g)) {x910_mmio_close(pin44);x910_mmio_close(pin45);return;}
            if(x910_touch4[4]==5 || !g.n)break;
        }
    } else {
        x910_touch4[4]=90;
    }
    x910_touch_report_now();
    x910_mmio_close(pin44);x910_mmio_close(pin45);x910_mmio_close(se);x910_mmio_close(gpi);
}
// C24 hardware: with the probe run before launchd the boot froze on the Apple logo and launchd never logged, so it runs from a
// thread call x910-touch-delay seconds later (UI already up: a freeze leaves the lock screen visible) and in levels:
// 1 = GCC CBCRs and TLMM only, 2 = stage 2, 3 = stage 3, 4 = stage 4, 5 = stage 4 with the SMMU bypass (above). x910_touch_stage counts each completed read.
// (The C24 freeze was the SE4 read without its clock, which stage 2 now votes first.)
static unsigned x910_touch_level;
static void x910_touch_run(thread_call_param_t,thread_call_param_t) {
    static const uint32_t cbcr[5]={0x184e4,0x2327c,0x23280,0x23284,0x23294}; // s4, m_ahb, s_ahb, core, core_2x
    bool running=true;
    for(unsigned i=0;i<5;++i) {
        x910_touch_clk[i]=x910_mmio_read(0x100000+(cbcr[i]&~0xfffu),cbcr[i]&0xfff);
        if(x910_touch_clk[i]>>31)running=false;
        x910_touch_stage=2+i;
    }
    for(unsigned g=0;g<2;++g) {
        uint64_t page=0x0f100000+(uint64_t)(24+g)*0x1000;
        x910_touch_gpio[g*2]=x910_mmio_read(page,0);x910_touch_gpio[g*2+1]=x910_mmio_read(page,4);
        x910_touch_stage=7+g;
    }
    // SE4 words (GENI_FW_REVISION_RO 0x68, GENI_IF_DISABLE_RO 0x64, SE_GENI_STATUS 0x40, SE_HW_PARAM_0 0xe24) only from
    // stage 2, once its clocks are confirmed running.
    (void)running;
    x910_touch_report_now();
    if(x910_touch_level>=2)x910_touch_stage2(x910_touch_level);
    if(x910_touch_level>=4 && x910_touch_stage==23)x910_touch_stage4(x910_touch_level);
    x910_touch_report_now();
}

// The 17 Data report's touch section (X910LegacyDisplayProbe.cpp 1362-1385), as one text, plus a copy into the BootLog page rows.
static void x910_touch_report_now(void) {
    // The stage thread call and the 5 ms polling thread call can both report around the hand-over (x910_touch6_start); the second
    // one skips instead of interleaving into the same buffers.
    static uint32_t busy;
    if(__atomic_exchange_n(&busy,1u,__ATOMIC_ACQUIRE))return;
    static char line[2800];
    char *out=x910_touch_report;const unsigned long capacity=sizeof(x910_touch_report);
    unsigned long used=(unsigned long)snprintf(out,capacity,"TOUCH lv=%u st=%u clk=%x/%x/%x/%x/%x gpio24=%x/%x gpio25=%x/%x se=%x/%x/%x/%x",
      x910_touch_level,x910_touch_stage,x910_touch_clk[0],x910_touch_clk[1],x910_touch_clk[2],x910_touch_clk[3],x910_touch_clk[4],
      x910_touch_gpio[0],x910_touch_gpio[1],x910_touch_gpio[2],x910_touch_gpio[3],
      x910_touch_se[0],x910_touch_se[1],x910_touch_se[2],x910_touch_se[3]);
    auto add=[&](void (*fill)(char *,unsigned long)) {
        if(used+2>=capacity)return;
        fill(line,sizeof(line));
        used+=(unsigned long)snprintf(out+used,capacity-used,"\n%s",line);
        if(used>=capacity)used=capacity-1;
    };
    if(x910_touch_level>=2)add(x910_touch_line2);
    if(x910_touch_level>=4)add(x910_touch_line4);
    if(x910_touch_level>=5) {
        add(x910_smmu_line);
        add(x910_touch_line6);
        if(used+64<capacity)used+=(unsigned long)snprintf(out+used,capacity-used,"\nGPIDOWN %u %x %x %x %x",
          x910_gpi_down[0],x910_gpi_down[1],x910_gpi_down[2],x910_gpi_down[3],x910_gpi_down[4]);
        if(x910_touch4[4]!=5 || x910_touch6[0]!=3)add(x910_gpi_dump_line);   // the GPI dump only while the bus is not polling
    }
    x910_touch_report_seq=x910_touch_report_seq+1;
    // Rows 24..47 of the board page text: each line of the report, wrapped at 119 characters. UNCERTAIN (see the head comment).
    if(&boot_progress_page_text) {
        unsigned row=24;const char *p=x910_touch_report;
        while(row<48 && *p) {
            unsigned n=0;
            while(p[n] && p[n]!='\n' && n<119)++n;
            memcpy(boot_progress_page_text[row],p,n);boot_progress_page_text[row][n]=0;
            ++row;p+=n;if(*p=='\n')++p;
        }
        for(;row<48;++row)boot_progress_page_text[row][0]=0;
    }
    __atomic_store_n(&busy,0u,__ATOMIC_RELEASE);
}

// Entry, called by native_legacy_display_late_probe (vendored sheng LegacyDisplayProbe.cpp:507) from bsd_autoconf, before launchd.
// x910-touch-probe=<1..5> (5 = full touch, as the 17 menu), x910-touch-delay=<s> (default 120, as in 17; measured from here, which on
// 27 is earlier than the 17 reference point "after Data").
extern "C" void native_touch_probe(void) {
    static thread_call_t call;
    if(!PE_parse_boot_argn("x910-touch-probe",&x910_touch_level,sizeof(x910_touch_level)) || !x910_touch_level
        || x910_touch_level>5 || call)return;
    call=thread_call_allocate(x910_touch_run,nullptr);if(!call)return;
    x910_touch_stage=1;
    unsigned delay=120;PE_parse_boot_argn("x910-touch-delay",&delay,sizeof(delay));
    printf("x910 touch: level %u in %u s\n",x910_touch_level,delay);
    uint64_t deadline=0;clock_interval_to_deadline(delay,(uint32_t)NSEC_PER_SEC,&deadline);
    thread_call_enter_delayed(call,deadline);
}
