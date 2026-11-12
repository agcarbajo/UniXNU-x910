# x910-gpu-lessons

> What made GPU composition work on X910, the upstream combination that works, and traps that cost attempts

GPU composition first worked on hardware with C54: addon `--publish --clients`, the list-reading `zzw-native-adreno-sandbox-grant.patch`, and `x910-gpu-delay=0` so the accelerator exists (about 80 s) when backboardd looks for Metal.

As of 2026-11-01 best build is V4 on CI branches `x910-v1` and `x910-v1-userland`: upstream UniXNU tree `f0721e97` (2026-10-30), Adreno `5c8c1453` plus 4 GiB aperture patch, Metal `ce5e19e3`, translator `720ef1ce`, keeping display `c031d88`. Its `NativeGOPWire.h` equals our display's.

**Why:** upstream HEAD plugin (U1-U4) expects a newer display driver: b3a8/RGhA framebuffers, compute `scanout_opaque`; result was a black screen with few frames. Check `git log` of gitlinks in UniXNU for a tree whose display matches instead of mixing pins. CI compiles sheng `ae61b4d` from `sources.lock.json`. Do not trust simulator: it is skipped on these branches.

**How to apply:** read GPUC, GPUN, GPUT, GPUF, GPUX, COPY and GPUW0 rows; `gpu=0/0` does not reflect the hand-off path. fence-wait "timeouts" are 100 us polls, not stalls. `pipelines.log` is readable on Data with tools/scan_x910_data_text.py. Widgets fail because RenderBox draws into RGB8_444_2P (542) on `_RB4` surfaces; only a newer translator may handle it. Fallback kernel: tools/restore_x910_fallback_kernel.py (ESP has room for only two kernels; never delete before verifying a copy). See also [x910-touch-lessons](x910-touch-lessons.md).
