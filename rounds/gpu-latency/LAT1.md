# LAT1 analysis (in progress Sat Nov  7 02:51:34 CET 2026)

Run: lat1 (r40, v124 = lat1 args, app28), export at log 392 s = uptime ~430 s; S/T rings cover uptime 69-430 s, so all 8 launches
(uptime ~335-420) are in. Files: artifacts/ipados27-logs/lat1/untagged-41423f5f/run/diag. frames.trace present (24.5 MB).
Note: lat_analyze.py CP-clock offset fixed (99th percentile of submit - cp_start; check: 0 of 3312 jobs end after the driver saw them).

## (1) Held flips, uptime 330-430 s (lat_analyze.py -> lat1-analyze-330-430.txt)
- 1214 swaps, 774 held (64 %). Mean hold 8.92 ms = backboardd's own GPU execution 8.41 ms (94 %) + other processes 0.09 ms
  + GPU idle while pending 0.43 ms + detection tail (last job end -> display saw it) 0.32 ms.
- backboardd: 1350 jobs, mean 6.64 ms GPU, p90 15.84 ms, all on ring 0. Other pids 146 jobs on ring 1 (MercuryPosterExt 17 x 8.1 ms,
  SpringBoard 36 x 0.9, MobileNotes 57 x 0.3, iconservicesagent 26 x 0.5, WidgetRenderer 8 x 0.4, WebKit 1 x 0.01).
- compositor queue delay (CP start - submit, calibrated) median 0.0, p90 2.9 ms. V->flip median 4.1 p90 17.6 ms; latch median 6.9 ms.
- Slowest holds are 24-29 ms of pure backboardd GPU time (idle/tail < 1 ms), except the first launch frame at 330.9 s (101 ms: 70 ms
  GPU idle while pending + 16 ms other pids = MercuryPoster wallpaper jobs on ring 1 in the global prefix).
=> The ~9 ms is the compositor's own GPU execution. Lock, poll, ring switches and other pids are < 1 ms per held flip on average.

## (2) Turnip passes of backboardd, uptime 335-430 s (passes.py on latency.frontend.jsonl = decoded m2v/frames.trace -> lat1-passes-335-430.txt)
- Turnip pass mode (turnip-gmem-mutable-swap.patch: rec.mode = !sysmem ? 0 : autotune-sysmem ? 1 : 2): mode 0 = GMEM 12203 passes,
  mode 2 = sysmem (forced/other reason) 680, mode 1 = 0. => backboardd renders ~95 % of passes in GMEM in this round, NOT sysmem
  (TU_DEBUG "sysmem" from sheng-fb-bgra=1 is not in effect in backboardd; unverified why - check /private/var/ngpu/tu_debug / env).
- 1231 command buffers (= 1231 kernel submits, one per frame), 12883 passes: 14.4 passes per command (p90 33), 49 draws,
  31285 kpx per command = 5.7 full screens of pixels per frame.
- Pass GPU time (Turnip RB_DONE_TS stamps) 5115 ms total: full-screen 2960x1848 GMEM passes 3485 (2.8 per frame) = 4566 ms = 89 %,
  mean 1.31 ms, p90 3.5 ms, 6.4 draws each; full-screen sysmem passes 324 = 243 ms (mean 0.75 ms, 23 draws); small (<50 kpx) 7453
  passes = 144 ms; medium 1480 = 132 ms; large 141 = 29 ms. Blits 0.
- Command timing: created->committed median 0.9 ms (p90 3.7), committed->scheduled median 3.4 ms (p90 12.7: encode thread + submit),
  scheduled->completed median 5.7 ms (p90 18.5). Kernel submit call median 524 us, no sync or ring-space waits.
- CAVEAT: frames.trace lost 31 % of pass records (pass sequence 13896..32500 in the window: 12883 of 18605 present; Turnip's 512-entry
  pass ring overflows). command_summary counts 17707 passes / 1231 frames = 14.4 per frame. Corrected for the loss, pass time ~= 7.4 s
  of backboardd's 8.4 s job GPU time (~88 %): little GPU time is outside render passes.
- Per job (jobpasses.py, passes given to the next kernel submit after their record time; -> lat1-jobpasses-335-430.txt):
  jobs 0-4 ms: 657 (light frames, 1.15 ms, 1.7 full-screen passes); 8-16 ms: 388 (12.3 ms, 16 passes, 4.5 full-screen ~7.3 ms recorded);
  16+ ms: 125 (19.4 ms, 17.5 passes, 4.9 full-screen ~7.8 ms recorded). Heaviest: 28.1 ms, 45 passes (402.1 s).
  A typical 12 ms frame: 5 full-screen 2960x1848 GMEM passes (4.9, 2.4, 0.5, 1.9, 1.5 ms) + ~17 small passes (53x53 icons, 709x30
  labels, and a 256x192 -> 12x10 downsample chain = blur/average pyramid, 0.01-0.08 ms each).
- Full-screen passes by target (lat1-fullscreen-flags.txt): LINEAR target with LOAD+STORE in GMEM = 2981 passes, mean 1.33 ms,
  83 % of full-screen GPU time (the scanout surface is linear; every pass re-loads and re-resolves the whole 21.9 MB surface);
  tiled noload GMEM 344 x 1.16 ms (8 %); linear load sysmem 315 x 0.77 ms (5 %). Same-draw-count comparison, linear LOAD+STORE:
  GMEM vs sysmem mean ms: 5 draws 1.34 vs 0.76, 6: 1.99 vs 0.86, 7: 0.67 vs 0.38, 8: 1.17 vs 0.39, >=10: 1.68 vs 1.01.
  Full-screen pass floor 0.117 ms/Mpx (~0.64 ms per pass); a 1-draw full-screen GMEM pass costs 1.52 ms (load + resolve 2 x 21.9 MB
  + source read ~ 44-66 MB at ~30-45 GB/s: bandwidth-bound).

## (3) GPU job timeline (jobs.py -> lat1-jobs-335-430.txt)
- CP idle while a job was already submitted: 10 ms in the whole 95 s window (negligible). backboardd submit -> CP start: median 0,
  p90 2.9 ms, p99 22.9 ms (behind its own previous frame / an 8 ms MercuryPoster job).
- Preemption: backboardd always on ring 0 (priority high); 41 of 1244 backboardd jobs (3 %) were submitted while the CP ran ring 1,
  3 with a switch in flight. Other pids: 105 jobs, 51 ms GPU in 95 s; between consecutive backboardd jobs: MobileNotes 57,
  SpringBoard 35, iconservicesagent 10, WebKit 1, mediaplaybackd 1. Exception: first launch frame (330.9 s) held 101 ms
  (70 ms GPU idle while pending + 16 ms MercuryPosterExt wallpaper jobs on ring 1 inside the global prefix).
- GPU busy (union of stamped jobs) 8.9 % over the 95 s window: frames come in bursts; within frames the GPU runs the compositor.

## (4) Clock during the work
- GPU level at submit of backboardd jobs: 680 MHz 763 jobs (86 % of GPU time), 615 MHz 476 (14 %), below 615: 5 jobs.
  The clock is at 615-680 MHz for essentially all frame work (sheng-gpu-dcvs=2).

## Fixes ranked by expected GPU ms saved per heavy launch frame (heavy = 8-28 ms jobs, ~40 % of frames, the visible stutter)
1. Stop re-loading/re-resolving the linear scanout surface in GMEM. 83 % of full-screen GPU time is LINEAR+LOAD+STORE GMEM passes
   (~5-6 per heavy frame after the 31 % record loss, 1.33 ms each); the same pass class in sysmem costs ~40-65 % less at equal draw
   counts. Test with the existing Turnip switch sheng-tum=s (12 B; tu_sheng_render_mode, turnip-gmem-swap-trace.patch: every pass
   in sysmem, read by Turnip itself through kern.bootargs, so it applies even though TU_DEBUG=sysmem evidently does not). Expected
   -2.5..-4 ms per heavy frame (5-6 x ~0.56 ms); risk: the 8 % tiled-noload GMEM passes may get slower; sysmem was the intended
   default anyway. Targeted version (Mesa use_sysmem_rendering): sysmem when the color attachment is TILE6_LINEAR with
   loadOp LOAD and the render area is the full surface; GMEM otherwise.
   NOTE for perf4: backboardd already renders 95 % of passes in GMEM in lat1, so TU_DEBUG=nocb should change little for it
   (sheng-fb-bgra=1's "sysmem,nocb" is not in effect in backboardd; cause unverified: setenv overwrite=0 / Turnip read order).
2. Fewer passes onto the scanout surface (metal2vulkan): CA's frame lands as ~5 render passes on the same linear surface, each
   LOAD+STORE (~1 ms of load+resolve each in GMEM, ~0.4-0.6 in sysmem). Keeping one Vulkan render pass across consecutive encoders
   that target the same attachment with LOAD (offscreen pyramid passes moved before it) would save (n-1) x that: ~3-4 ms per heavy
   frame in GMEM, ~1.5-2 ms in sysmem. Code in metal2vulkan (not in this tree); larger effort.
3. Bandwidth: full-screen passes run at ~0.12 ms/Mpx, 1-draw passes ~1.5 ms (~30-45 GB/s): bandwidth-bound. x910-ddr-vote=8191
   (perf4) raises the APPS DDR/LLCC floor; gain unknown (depends on the DDR level the GPU's own BW vote gets, bw 5 at 680 MHz).
   Compare perf4's GPU ms/flip (busyperflip.py/busycorr.py) with launch2 (6.7-9 ms, 16 ms last window).
4. Fewer CA passes (no code, visual change): Reduce Transparency / Reduce Motion remove backdrop/blur and zoom intermediates; each
   avoided full-screen pass ~1-1.5 ms.
5. launch3 (own fence + DCVS kick): at most ~0.5-0.8 ms per held flip (other pids 0.09 + idle 0.43 + tail 0.32 ms) and it removes
   the 100 ms first-launch outlier (MercuryPoster ring-1 jobs in the global prefix). The DCVS kick buys ~0: 99.6 % of backboardd
   jobs already start at 615-680 MHz.
6. CA_FORCE_TRIPLE_BUFFERED_LATENCY on backboardd: saves no GPU ms; may hide the CPU part (committed->scheduled median 3.4 ms,
   p90 12.7 ms on the encode thread + kernel submit 0.5 ms) by overlapping it with the previous frame's GPU work.
Diagnostics: Turnip's 512-entry pass ring drops 31 % of pass records during launches; enlarge it (tu_pass_ring) or drain faster
before relying on per-frame pass sums. lat_analyze.py offset fix: 99th percentile (was 1st: wrong sign).
