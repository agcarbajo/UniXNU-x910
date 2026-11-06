// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910 iPadOS 27 display1: definitions for what sheng's display archive gets from objects the X910 kernel does not build yet.
//  * sheng's board probes, which native_legacy_display_late_probe (LegacyDisplayProbe.cpp, inside its extern "C" block) calls
//    before publishing the display. The X910 versions (WCN7850 Wi-Fi, SM5714 battery, ...) replace these one by one; until then
//    nothing is started for them. touch1: native_touch_probe (X910TouchProbe.cpp, GT9916), native_hid_input_probe (sheng
//    HidInputProbe.cpp) and sheng_buttons_probe (sheng ButtonProbe.cpp) are real now.
//  wifi1: sheng_wifi_probe is sheng's WifiProbe.cpp now.
//  audio1: sheng_adsp_probe is sheng's AdspProbe.cpp (X910 carveout).
//  battery1: sheng_battery_probe is package/X910Battery.cpp (SM5714 over the I2C master hub).
//  audio1: sheng_audio_probe is package/AudioProbe.cpp (X910 adaptation).
//  bl1: sheng_backlight_probe is package/X910Backlight.cpp (DCS 0x51 over the DSI command DMA).
//  (GPU power and the Adreno fence/trace symbols now come from GpuPowerProbe and Adreno740: CONFIG_XNU_NATIVE_ADRENO=y.)
#include <IOKit/IOLib.h>
#include <stdint.h>
extern "C" {
}
