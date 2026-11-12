# x910-autonomous-loop

> How the X910 tablet returns to TWRP on its own for unattended test rounds, and traps found setting it up

Since 2026-11-02 the owner wants unattended test rounds. Boot arg `x910-return-twrp=<s>` (kernel V8) writes `boot-recovery` to misc and resets; `adb wait-for-recovery` then returns. TWRP clears misc itself (hash e1449a54).

TWRP cannot live in `boot`: truncated to 93.18 MiB it hung at the Samsung logo and the owner had to rescue it by keys. Restore: UEFI v27 358e8a72.

**Why:** the owner plans a camera so Claude can test alone.
**How to apply:** warn before any test that can leave the tablet stuck. In Git Bash use `MSYS_NO_PATHCONV=1` for adb with device paths, or writes silently do nothing; never trust a "returned to TWRP" without checking /proc/uptime and that the owner did not intervene.

Panic trap (found 2026-11-02): the candidate's panic screen (sheng `xnu-panic-screen.c`, patched in by `tools/prepare_source_xnu_test.py`) takes over `panic()` and `panic_trap_to_debugger` at their first instruction and parked forever, so no hook inside XNU's panic path ever runs. V16 adapts a copy that resets 30 s after drawing, and arms the Gunyah watchdog (SMCCC 0x86000005..8) with the return. Report rows (GPUB/GPUU) can be from an earlier boot; check uptime.

Battery (V21 works, 2026-11-02): GENI I2C FIFO needs msb_to_lsb packing (bit 4 in each pack vector) or every byte is bit-reversed; leave TLMM pins as found (0x1807). Each round drains the battery even on the PC's USB; stop rounds near 10 %.

See [x910-gpu-lessons](x910-gpu-lessons.md).
