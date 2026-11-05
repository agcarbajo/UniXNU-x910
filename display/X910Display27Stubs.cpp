// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 iPadOS 27 display1: definitions for what sheng's display archive gets from objects the X910 kernel does not build yet.
//  * sheng's board probes, which native_legacy_display_late_probe (LegacyDisplayProbe.cpp, inside its extern "C" block) calls
//    before publishing the display. The X910 versions (GT9916 touch, PMIC buttons, WCN7850 Wi-Fi, SM5714 battery, ...) replace
//    these one by one; until then nothing is started for them.
//  * The Adreno fence counters and GPU trace ring (Adreno740) that NativeLegacyDisplay imports weakly. A static kernel link cannot
//    leave a weak import undefined, so these report a GPU with no outstanding work and tracing off: every fence query is complete
//    at once, which is the CPU-copy display's meaning (no GPU ever writes a surface on this kernel).
#include <IOKit/IOLib.h>
#include <stdint.h>
extern "C" {
void native_hid_input_probe(void) {}
void native_touch_probe(void) {}
void sheng_cpufreq_probe(void) {}
void sheng_gpu_power_probe(void) {}
void sheng_wifi_probe(void) {}
void sheng_adsp_probe(void) {}
void sheng_battery_probe(void) {}
void sheng_audio_probe(void) {}
void sheng_buttons_probe(void) {}
void sheng_backlight_probe(void) {}
void sheng_dpu_probe(void) {}
bool native_adreno_fences(uint32_t *submitted, uint32_t *retired)
{
    if (submitted) *submitted = 0;
    if (retired) *retired = 0;
    return true;
}
bool native_adreno_fences_detail(uint32_t *submitted, uint32_t *retired, uint32_t *detail)
{
    (void)detail;
    return native_adreno_fences(submitted, retired);
}
int native_gpu_trace_enabled(void) { return 0; }
void native_gpu_trace_record(uint32_t, uint32_t, const uint64_t *, uint32_t) {}
}
