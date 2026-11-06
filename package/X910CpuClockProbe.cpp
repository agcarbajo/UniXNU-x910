// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 (clk1): the real core clock of each CPU, measured, with boot argument x910-cpu-clock=1. The EPSS domain state says the X3 (cpu 7,
// domain 2) runs at 595 MHz while level 21 is requested (ddr4 [clocks] row), as Snapintosh saw its A16 prime core held back by firmware;
// whether the core really runs that slowly is measured here without the PMU (an EL2 trap would be fatal): a kernel thread binds itself
// to one CPU at a time (thread_bind, then a block to migrate), disables interrupts and runs 2 million iterations of a dependent
// add/cmp/branch loop (about one iteration per cycle on these cores) against the system timer. MHz = iterations / elapsed microseconds,
// so d1 (A715/A710, 2707 MHz by its domain state) calibrates the loop's iterations per cycle. Every 10 s, cpus 0, 3 and 7; a measurement
// costs at most ~4 ms with interrupts off (600 MHz).
#include <IOKit/IOLib.h>
#include <kern/thread.h>
#include <kern/clock.h>
#include <kern/processor.h>
#include <pexpert/pexpert.h>

extern "C" processor_t thread_bind(processor_t);
extern "C" int cpu_number(void);

// [0..7] last MHz measured per CPU (0 = not measured), [8] rounds done, [9] the CPU the thread last ran on when it expected another.
extern "C" {volatile uint32_t native_cpu_clock[10];}

namespace {
constexpr uint64_t kIterations = 2000000;
constexpr int kCpus[3] = {7, 3, 0};

uint64_t spin(uint64_t n) {
    uint64_t x = 0;
    __asm__ volatile("1:\n\tadd %0, %0, #1\n\tcmp %0, %1\n\tb.lo 1b" : "+r"(x) : "r"(n) : "cc");
    return x;
}

void clockThread(void *, wait_result_t) {
    thread_set_thread_name(current_thread(), "x910-cpu-clock");
    IOSleep(30000);
    for (;;) {
        for (int cpu : kCpus) {
            processor_t target = cpu_to_processor(cpu);
            if (!target) continue;
            thread_bind(target);
            thread_block(THREAD_CONTINUE_NULL);
            if (cpu_number() != cpu) {native_cpu_clock[9] = (uint32_t)cpu_number(); thread_bind(PROCESSOR_NULL); continue;}
            const boolean_t enabled = ml_set_interrupts_enabled(FALSE);
            const uint64_t t0 = mach_absolute_time();
            spin(kIterations);
            const uint64_t t1 = mach_absolute_time();
            ml_set_interrupts_enabled(enabled);
            thread_bind(PROCESSOR_NULL);
            uint64_t ns = 0;
            absolutetime_to_nanoseconds(t1 - t0, &ns);
            native_cpu_clock[cpu] = ns ? (uint32_t)(kIterations * 1000 / ns) : 0;
        }
        native_cpu_clock[8] = native_cpu_clock[8] + 1;
        IOSleep(10000);
    }
}
}  // namespace

extern "C" void x910_cpu_clock_probe(void) {
    unsigned enabled = 0;
    if (!PE_parse_boot_argn("x910-cpu-clock", &enabled, sizeof enabled) || enabled != 1 || native_cpu_clock[8]) return;
    thread_t thread = nullptr;
    if (kernel_thread_start(clockThread, nullptr, &thread) == KERN_SUCCESS) thread_deallocate(thread);
}
