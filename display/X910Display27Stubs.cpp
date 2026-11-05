// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 iPadOS 27 display1: definitions for what sheng's display archive gets from objects the X910 kernel does not build yet.
//  * sheng's board probes, which native_legacy_display_late_probe (LegacyDisplayProbe.cpp, inside its extern "C" block) calls
//    before publishing the display. The X910 versions (GT9916 touch, PMIC buttons, WCN7850 Wi-Fi, SM5714 battery, ...) replace
//    these one by one; until then nothing is started for them.
//  (GPU power and the Adreno fence/trace symbols now come from GpuPowerProbe and Adreno740: CONFIG_XNU_NATIVE_ADRENO=y.)
#include <IOKit/IOLib.h>
#include <stdint.h>
extern "C" {
void native_hid_input_probe(void) {}
void native_touch_probe(void) {}
void sheng_cpufreq_probe(void) {}
void sheng_wifi_probe(void) {}
void sheng_adsp_probe(void) {}
void sheng_battery_probe(void) {}
void sheng_audio_probe(void) {}
void sheng_buttons_probe(void) {}
void sheng_backlight_probe(void) {}
void sheng_dpu_probe(void) {}
}
