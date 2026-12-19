# x910-perf-gpu-levers

> Where compositor GPU time goes on the X910 iPadOS 27 port and the levers built 2026-11-08 night (surface twin, slim GMEM, translator 0034), with their measured effect

## Maps on the installed 24A446 test build (2026-12-10)

The native Maps app rendered the Madrid base map and visibly changed the
viewport during the pan, spread and pinch sequence. The first run used an
inactive compositor trace. A diagnostic retry exported the kernel swap ring
after three pan and three zoom windows with Maps in the foreground. An
earlier set of lock-screen gestures was discarded.

| Variant | Pan latches/s | Zoom latches/s | Longest in-gesture gap |
| --- | ---: | ---: | ---: |
| Installed reference | 23.7 | 19.7 | 392 ms |
| Skip unused damage tracking | 21.7 | 27.0 | 125 ms |
| Per-ring kernel fence check | 23.2 | 27.5 | 84 ms |

Each row is one boot with the same panel mode, Turnip library and
diagnostic menu. The frontend and kernel changes ran separately. Rates
use the full duration of each gesture group. The frontend variant gave a
mixed result. The five original ESP hashes were verified after each boot.

In the reference, Maps used GPU ring 1 and `backboardd` used ring 0. GPU
submissions in the measured gesture windows were all at level 8. During
the 392 ms gap, one swap spent 364 ms waiting for its GPU fence and about
2 ms from flip to latch. Roughly 302 ms of the wait had no stamped GPU job
running. The source change retains the existing per-ring fence check in
Adreno740. It allows a completed high-ring job to enter the normal
retirement path while an older job on the other ring is pending. A host
fixture reproduced the wrong pending state with the old function and passed
with the restored per-ring check, including the unknown-fence fallback. The
arm64e unit compiled, the previous kernel link was reproduced except for its
UUID, and the candidate passed prelink, sealing and loader simulation.

The per-ring kernel reduced the longest gap inside the gestures in this
sample. The new trace still recorded a 335 ms fence wait between zoom-out
and the next swipe. Roughly 290 ms had pending work and no stamped GPU job
running. Both rings had jobs whose submission samples showed a switch in
flight. Timing CP switch completion and write-pointer restoration can
distinguish that delay from ordinary GPU execution in the next trace.

`rounds/prof/swaps.py` now takes `--gesture-us START END` in the kernel swap
ring's microseconds. Use explicit pan and zoom windows when comparing a
candidate so gaps of 50 ms or more remain in the interval distribution.
The helper reports those bounds for `swipe` and for the new two-contact
`pinch` command. Run pan, spread and pinch on the same cached map view.
The candidate helper passed signing and the host loader simulation.

The carried AdrenoMetal changes now skip per-command-buffer damage tracking
when partial surface copy-back is disabled. Normal surface copies still use
the existing path. The patched arm64e frontend compiled and linked into a
signed bundle with the existing bridge and was exercised in the comparison above.

The closest public rendering reference is `sheng` on SM8550/Adreno 740.
Its newer frontend documents zero-copy host texture imports and scheduling
changes, with the published validation performed on its own hardware.
[Sheng port](https://github.com/UniXNU/UniXNU-sheng),
[AdrenoMetal validation](https://github.com/UniXNU/AdrenoMetal).

HakiOS reported that a QuartzCore heartbeat setting raised app cadence on
its iOS 16.5 Redmi `renoir` port. The X910's own iPadOS 27 diagnostics
already saw a 120 Hz display mode. Future cadence tests should distinguish
the app's selected display-link rate from renderer throughput and the
panel's latch rate. [HakiOS heartbeat comparison](https://github.com/oosexgang/hakios-xnu-kernel/issues/40).

Facts measured 2026-11-08 (perf18c/perf19/perf19b, rounds/prof/ab.py, frames1-style listings):
- App-open frame ≈ 18.5 ms GPU: one 1850x2962 offscreen pass (fs tu hash 6cfb0de8, 344 instr, 11 draws) ≈ 7 ms in EVERY frame of some animations (8 to 151 times per run), the rest are 2960x1848 c3 screen passes (surface + memoryless RGBA16F + R32F) 0.3-2.5 ms each, wallpaper 3744x3024 ≈ 1.6 ms. Frames 40-90 ms apart; compositor commit→complete p90 ≈ 56 ms (GPU queue backs up behind its own frames).
- Compositor CPU (bbd.sshot, rounds/prof/waits.py FILE SYMS TID): CA render thread idle 84 % (waits vsync), 9 % in commitAndWaitUntilSubmitted → encodeDrain. Shader `prime::run` thread burns a core walking the cache dir (fts) during opens.
- Turnip on A740 (a7xx_gen2, ubwc_all_formats_compatible=False): MUTABLE_FORMAT without a format list ⇒ no UBWC AND linear (fmt_list_has_swaps). Translator patch 0034 (bridge/patches/0034-own-texture-view-list.patch) lists own PixelFormatView textures' views.
- Surface twin (frontend, env NB_SURFACE_PROXY=1 in backboardd): display IOSurface textures render into a private tiled twin, copied back once per command buffer. Works, correct image; c3 GMEM pass 1.32→1.12 ms, sysmem 1.16→0.78 ms (perf19). TWIN telemetry row.
- Slim GMEM (Turnip patch patches/mesa/turnip-slim-gmem.patch, env TU_SLIM_GMEM=1): passes whose memoryless colors no draw/clear writes use tiles of the surface alone (16→4 B/px). Trace flag 0x40, RM row "slim". Excluded: input attachments (fbfetch), >1 subpass, depth. First test = perf21 (window86).
- GD 60 fps: UIScreen.maximumFramesPerSecond = round(1/_refreshRate), _refreshRate = 1/FBSDisplayConfiguration.refreshRate (= current FBSDisplayMode refreshRate); returns 60 only for SDK<15 apps. CADisplay here: refreshRate 0.00833 (a period), mode 2960x1848@120. GD 2.208 (SDK 26.1) asks setPreferredFrameRateRange; its thread is idle ⇒ the display link is held at 60. Cause still open (dlrate test).
- Helper: never call unverified selectors in the helper process (dlrate v1 crashed it → round lost); risky probes run via spawnReport child (`--dlrate`).
- Build env: plugin needs PATH with ~/x910-build/shaderc/bin; Turnip needs ~/x910-build/glslang/bin; Mesa/bridge changes must be recorded patches (adreno-compiler-inputs.json / build-adreno-metal-bridge.py PATCHES); generate a Mesa patch by applying recorded patches with `patch -p1` (git apply fails on the /dev/null header).

Night 2026-11-08/09 (after perf22):
- perf22 hung at the Notes open (GPU stopped completing at t=209.1 s while backboardd kept submitting at 120 Hz; network died, back to TWRP at 300 s). Not slim: no pass took it (RM slim 0). Sporadic (perf10 hung too). Data after a hang: `rounds/backup27_store.py OUT` (now retries short adb reads), `build27_data_image.py <round>k/x910-data27.dbr STORE OUT`, detach older images first (same APFS container UUID blocks the attach), `hdiutil attach -nomount -shadow S -imagekey diskimage-class=CRawDiskImage OUT`, `mount_apfs -o rdonly`.
- Slow frames (commit->Finished >33 ms, ~70-90 per opens run) per `rounds/prof/gputail.py` / `stages2.py`: own GPU work 10-16 ms (≈3.7 full-screen c3 GMEM passes ≈3.6 ms + wallpaper 3744x3024 ≈0.9 ms + others) but GPU span ≈30 ms (≈10 ms of gaps: other processes' GPU work), queue p90 35 ms. Kernel submit call ≈0.3 ms; no sync/space waits.
- Slim never applied because CA shaders read input attachments (fbfetch): gl32 rewrites the first attachment's GMEM input descriptors' pitch at tu_cmd_render; trace ds bits 2-7 = reason (`rounds/prof/slimwhy.py`).
- Pipeline cache works on warm boots (≈0.7 s compiles/boot); every NEW Turnip build starts cold (perf21: 20 s of compiles) → rounds must warm up before measuring (window88 opens twice, `prof/cuttrace.py`).
- Surface twin bug: matched by IOSurface id only → "copy back refused Copy(Region)"; gl32 matches id+size and copies in again when a twin is retaken.

Night 2026-11-09 (perf23-perf25):
- Hangs perf22-perf24 (full system, kernel alive in perf24): each 1-2 s after msgbuf "memorystatus: freezing (general) pid N [AppStore]" (the freezer, swap on the Data volume; seen only once the tablet was charged). GPU idle, all runtime threads idle, SpringBoard/runningboardd/launchd waiting. Helper now sets `vm.freeze_enabled=0` at every start (remote cmd `sysctl NAME [VALUE]`); verify in perf25+.
- Kernel GPU trace: menu v157 (`sheng-gpu-trace=1` replacing log-gpu=1) exports at log time 180 s; pull with `rounds/diag27_pull.py LOG.bin OUT` (region = first_lba - export_below + diag_first), decode with UniXNU-sheng-ipados27/scripts/decode-gpu-trace.py; files/kernel.rings.txt T rows = per-job CP start/end ticks (19.2 MHz, same clock as Turnip pass stamps), latency.jsonl = per-thread user stacks (plugin slide from frames.trace type-19 string addresses vs the addon's binary).
- Other processes use little GPU (backboardd 6.5 s vs 0.4 s all others). Long jobs (26 ms median) have only ~6 ms of render passes: the rest is non-pass work.
- CA's RGBA16F/R32F colors ARE memoryless; translator recorded passes inline and split them at a later memoryless write (PS row "ml"): backings cleared+loaded+stored → slim reason 14. Patch 0036 records passes with memoryless colors at their end (env M2V_INLINE_MEMORYLESS=1 restores). 0035 = DontCare stores stay DONT_CARE on Turnip.
- Shadowed textures (L row: sh/cp/bk) copy ~850 MB back in a run: next lever.

Night 2026-11-09 later (perf25-perf31, plugin gl35-gl41, translator 0035-0038):
- Turnip transfer trace (gl37+, frames.trace type 7 modes 3-11: copy, blit, clear, dispatch, buffer op, image->buffer, init_hw, close flush, preempt snap; ring 8192): `rounds/prof/xfer.py`. init_hw/flushes are cheap (8 µs/2 µs). Non-pass GPU time = image->buffer twin copy-backs (2960x1848, 0.8 ms each) + rotation dispatches (65535x2 groups, 8.3 ms each: the rotated 1850x2962 app snapshot, loaded every frame of open/close animations).
- Twin A/B (perf30 no twin): passes +1 s → keep NB_SURFACE_PROXY=1.
- Slim works since gl40 (A740 has no generic clear: idle color GMEM clears recorded and NOPed; inputs read tracked per attachment): ~1350 full passes slim at ~0.4-0.5 ms; passes that write CA's RGBA16F/R32F (glass) stay full (~2.4 ms).
- 0036 removed ~530 inline splits/round; 0037 merges contiguous row copies + Turnip RowCopiesDispatchFaster; 0038 rotation kernel on a 2D grid without integer division (untested at time of writing: perf32/window97).
- Bridge NativeMetalObjects.rs answers minimumLinearTextureAlignment 64 (Adreno's) instead of 16: pitch-refused shadows 665→0.
- No-swap: boot-arg vm_compressor=2 (menu v158) works (freeze sysctl then EINVAL, no hangs); ADT bl11 = bl9 + /defaults kern.vm_compressor=2 (`rounds/adt_add_default.py`), loader test PASS. use17 candidate (use17k, make-use17.sh, addon use17a gl42 / use17b gl41, ADT bl11, menu v156) built, NOT approved; validation round window98.sh (use17t); restore-use2.sh prefers use17k once use17k/APPROVED exists.

**Why:** owner wants 120 fps in every animation and GD; these are the measured bottlenecks and tools.
**How to apply:** compare rounds with `rounds/prof/ab.py A B`; keep twin/slim env-gated until a round proves them, then put them in the use addon env. Related: [x910-perf-20261108](x910-perf-20261108.md), [x910-gpu-plugin-packaging](x910-gpu-plugin-packaging.md), [x910-addon-job-env](x910-addon-job-env.md).

Night 2026-11-09 05:00-06:30 (perf33-perf36, gl44-gl48, tools in x910-payload/rounds/tools: build_plugin.sh TAG, make_addon.sh BASE OUT [ENV-JSON], regen_turnip_patch.py, regen_translator_patch.py NAME FILES):
- 0039 (shadow copy back instead of merge) on in EVERY process froze the whole system (kernel log stops, watchdog -> TWRP ~210 s) when WidgetRenderer_Default drew its first widgets (perf33, perf34). Now opt-in: M2V_SHADOW_COPY_BACK=1 (set only in backboardd's job env): perf35 ran clean. It did NOT remove the 8.3 ms 65535x2 dispatches (dispatch total even rose): those are not (only) merges.
- Turnip CP stamps (modes 12/13, CP_REG_TO_MEM of 0x0980) are safe (Turnip's autotune snapshot already reads that counter every primary); gated by TU_CP_STAMPS=1.
- frames.trace pass ring (TU_PASS_RING 8192, read every 250 ms, only records >300 ms old) OVERFLOWS in animations (~400 records/frame): seq holes of ~8190 -> the "4-25 ms CP gaps inside jobs" were mostly lost records. gl48 = ring 65536. Kernel T rows (job CP start/end) are reliable; "bufs" = IBs, not primaries.
- Real facts: during app open/close animations EVERY compositor frame is one kernel job of 16-57 ms (30-70 primaries): GPU-bound ~25-30 fps; and CA's CPU took up to ~69 ms from command buffer creation to commit for those frames (GPU idle meanwhile). Per-icon shadow round trips (copy>img, gmem, img>buf, dispatch merge; sizes 52..76 px growing per frame) fill those frames.
- Shadow cause: textures over MTLBuffers whose rows have padding (bytesPerRow > width*bpp) — HostPageTexturePolicy::InPlaceWrites lifts `holding` but linear_plan::aliases -> texels_alone still refused every padded layout. Patch 0040-padded-rows-in-place.patch (opt-in M2V_PADDED_IN_PLACE=1, backboardd) aliases them as linear images: first test perf36 (window102).
- Safari: YouTube page loads (blank at 12 s, page at 25 s) but video needs a tap to play: helper `tap X Y` (normalized), next rounds tap ~0.35 0.55.
- smooth.py baseline: perf32 41.4 % animation time lost, perf35 42.6 %.

Night 2026-11-09 06:30-07:50 (perf38-perf42, gl49-gl52) — THE lever found:
- Per-frame shadow work came from CA's HEAP textures (backboardd: ~4,000 BGRA8/RGBA16F render targets per opens run, icons to the 1850x2962 snapshot): heap.rs held_to_metal -> Shadow when Turnip's image exceeds Metal's modelled size/alignment, then AliasRoute::Tiled (copies in/out of Metal's tiles: the 8.3 ms 65535x2 dispatches, img>buf, copy>img). Patch 0044 (M2V_HEAP_DEVICE_SIZES=1, backboardd) answers the device's size and binds the image in the heap: perf42 copies 12016->120, texels back 462M->0, dispatch 2.2 s->10 ms, smooth.py time lost 44.1%->32.4%, kernel job p99 43->21 ms, >16 ms jobs 5.2 s->3.0 s. GD and Home OK.
- Also built (env-gated, on in use18 bbd): 0040 padded rows in place (M2V_PADDED_IN_PLACE, no measurable effect), 0042 read-only host-page textures within 2 pages past memory (M2V_READ_OVERSHOOT: sh 769->0, no smoothness effect), 0041 shadow log (M2V_SHADOW_LOG=<file>, logs buffer + heap shadow reasons; file persists/appends across boots), 0043 M2V_NO_KEPT_BARRIERS (diagnostic: kept barrier cmdbufs are cheap).
- Dead ends: TU_DEBUG=nocb (concurrent binning off) = much worse (63 % lost); GPU already at level 8 in long jobs; Turnip CP stamps (modes 12/13) are written by BR and BV threads -> head/between/tail splits are ambiguous; use kernel T-row job durations (rounds/prof/jobstat.py) and smooth.py instead.
- Safari/YouTube: the page loads in ~25 s; the system sometimes hard-freezes (kernel log stops) while YouTube loads or after a tap (perf38 after tap, perf42 without tap; perf35/36/39-41 fine). Helper `tap` takes native portrait coords (touchrot), landscape coords miss.
- use18 = use17 + addon use18a (gl52, bbd env + M2V_SHADOW_COPY_BACK/PADDED_IN_PLACE/READ_OVERSHOOT/HEAP_DEVICE_SIZES), menu v161, rounds/make-use18.sh, restore-use2.sh prefers use18k/APPROVED; validation round window109 (use18t).
- perf43 (gl53: CP stamps wrapped in CP_THREAD_CONTROL BR so only BR writes them; TU_CP_STAMPS=1) on use18 levers: long jobs (>=8 ms) = 55 % inside primaries (fully traced: untraced 0.3 %), 45 % BR outside primaries: head (kernel start stamp -> first primary) ~2.6 ms/job, tail ~2.1 ms/job, ~0.15 ms per primary boundary. Suspect: BR/BV thread syncs at THREAD_CONTROL switches (kernel prologue/epilogue, Turnip CB barriers) = BR waiting for the binning thread. nocb is worse (binning moves onto BR). Next lever to study.
- NOTE: frames.trace record field r[1] is the frontend's record index (type 7/13 pairs -> step 2), r[3] is Turnip's seq: the "8192 ring overflow" diagnosis was based on r[1] and was wrong (the 65536 ring is harmless).
- saf1 (use18a addon, test entry): YouTube page loads (~25 s), no freeze, free memory dips to ~30 MB (WebContent ~650 MB, bbd ~720 MB, no swap); synthetic taps (touchrot 1 and 2 at 0.37,0.57) did not start playback; no com.apple.WebKit.GPU process appeared.

**2026-11-10 08:40 (perf48a, xfer.py):** per-primary overhead is negligible: close flush 28869 x ~1 us = 27 ms, init_hw 7 us each = 203 ms of 12.5 s GPU traced -> merging encoder primaries / skipping Turnip's end-of-cmdbuf CCU clean is NOT worth it. GPU time = GMEM passes 9.9 s (p90 1.4 ms, p99 6 ms: glass/blur) + twin copy-back image->buffer 2387 x 0.84 ms = 2.0 s + clears 0.26 s. Lean prologue (r66 sheng-gpu-lean=1, perf48a): head 18 % / tail 16 % vs 19/22 %, smoothness unchanged (79 fps, 57.7 % 1-vsync): not in use.
