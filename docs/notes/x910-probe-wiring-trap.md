# x910-probe-wiring-trap

> X910 27 build compiles display/LegacyDisplayProbe.cpp, not package/LegacyDisplayProbe.cpp; probes hooked in package/ never run (DSI/DDR rounds were void)

The X910 iPadOS 27 kernel build (`scripts/build-x910-legacy-display-27.py`) vendors `DEVICE/display/LegacyDisplayProbe.cpp`; `package/LegacyDisplayProbe.cpp` is NOT compiled. On 2026-11-06 the DSI (`x910_dsi_probe`) and DDR vote (`x910_ddr_vote_probe`) calls had been added to package/ only, so rounds dsi1/ddr1/ddr3 never ran them, and the "DDR vote hangs the board" conclusion was false (the hang was the launchd `No service cache` panic). Fixed in device commit 6d528d4.

**Why:** two near-identical copies of the file exist; the summary/plan said the probe was wired when it was not.

**How to apply:** new board probes go in `display/LegacyDisplayProbe.cpp` (native_legacy_display_late_probe); verify a new probe by its log row in the first round before drawing any conclusion from a hang. Build env: `rounds/build-kernel.sh LABEL` (DEVELOPER_DIR=Xcode_26.6, PATH bin27). Related: [x910-ci-lessons](x910-ci-lessons.md), [x910-night-20261105-lessons](x910-night-20261105-lessons.md).
- Same trap for the storage build: `storage/BootWatchdogPolicy.c` (and the other storage/*.c that build-sheng-source-storage.py takes with package=device/storage) is the compiled copy, not package/BootWatchdogPolicy.c (2026-11-06: r38 kept siriactionsd in the lite list). Check the built kernel strings after every such change.
