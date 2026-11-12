# x910-overnight-goal

> Owner's standing goal and priority order for autonomous X910 work (given 2026-11-05 ~01:30 before sleeping)

Work autonomously and nonstop toward iPadOS 27 with full hardware on the SM-X910: keep improving iPadOS 17 but start 27 as soon as viable, reusing what already works on 17. Priority: touch, WiFi, GPU, buttons, charging/battery; then BT, sound, keyboard cover, sleep/suspend, brightness, USB, S Pen; performance "AL MÁXIMO" (target games at 120 fps). Safari on 17 confirmed by the owner fixed in V46 (stays open).

**Why:** owner explicitly asked; they are not present to rescue the tablet.
**How to apply:** every round must return to TWRP on its own (x910-return-twrp entry, misc arming, watchdog); never leave a default entry that can loop or hang without return; check battery ≥15 %. Watch the screen via [x910-camera-obs](x910-camera-obs.md). Keep [no-confirmation](no-confirmation.md) safety checks.

- (2026-11-05 evening) Owner rules added: every hardware advance (sound, BT, Wi-Fi, brightness, battery) must be usable from iPadOS itself as on a real iPad (Settings, Control Center) — no owner-only paths. Performance: keep reviewing other projects (hackios, Snapintosh) for techniques; target = as close to Android as possible (CPU and GPU). Notes in docs/perf-ideas-hackios-snapintosh.md.
- Apps: no TrollStore on iPadOS 27; owner apps go ad hoc signed + CDHash in the owner trust module + addon `apps/` union over /Applications (`x910-apps=1`), registered by the per-boot LS store drop. Test driver: tools/x910-helper (launchd job, opens apps/URLs, injects HID touches).
- (2026-11-07 ~05:15, owner going to sleep) Night order: perf5 → bl10 (brightness) → Data copy → rot3 (landscape); if all fine, re-check performance again (insistent topic); then **auto-rotation** (turn the tablet and the UI follows: accelerometer → orientation), **Geometry Dash** working (PAC etc.), **Settings icons** still missing, **lock-screen long-press editor** (was buggy; untested since the iPad Pro 13" landscape layout). After that free choice: more hardware or max performance. Owner hopes for "un buen soporte de hardware" in the morning.
