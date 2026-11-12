# x910-gl-gd-debug

> How to read Geometry Dash (GL) diagnostics on the X910: problems.log persistence, status lines, dump.log, battery guard

2026-11-08, Geometry Dash black-screen hunt (plugin gl16-gl18, rounds glp7-glp10):

- GD's `<cache>/glesir/problems.log` lives in its app container and **survives boots**; old errors mix with new ones. Since gl16 each process starts its part with `=== pid N name at T`: read only the last part.
- gl17 adds `status T c<commits>/<fail> d<done> p<pipelines> x<problems> R<passes> D<draws> F<fullscreen passes> M<biggest pass KB-pixels> C<dispatches> B<blits>` every 300 commits. glp8: GD commits 60 fps, ~40 draws, 1 full-screen 2960x1848 pass per frame, 0 failures, yet the screen is black.
- gl18 dumps GD's command buffers 600 and 2400 to `glesir/dump.log` (pass targets incl. IOSurface id/format, first 64 draws, readback grid); round script window55.sh fetches it.
- Rounds refuse to boot at 5 % battery or less (`run_x910_timed_boot27.py`: "Charge the tablet first"; owner 2026-11-08: battery is no limit above 5 %, was 15 %). Test rounds run without `x910-audio` (owner sleeps nearby); the usable menu entry keeps audio.
- GL present path: GLEngine `_gliPresentViewES_Exec` → renderer flush → drawable callback (CAEAGLLayer) at drawable+0x320 fn +0x20; the renderer draws into an IOSurface texture (`GLDTextureRec::getIOSurfaceResource`).

- **Fixes that made GD draw (generic for any GL app):** gl19 answers `setColorStoreAction:atIndex:`/`setDepthStoreAction:` (AppleMetalGLRenderer opens passes with store Unknown; unanswered = DontCare, so GMEM full-screen frames were never stored); gl20 flips GL passes into an IOSurface (openGLModeEnabled) because `GLDContextRec::drawableInvert` (config bit 0x20) is 0 here while CA shows EAGL image-queue surfaces top row first. gl21 starts the GL log at the GL queue (cached shaders never call newFunctionWithGLESIR).
- **Where GD can run:** x910-apps=1 (union over /Applications) → GD works, staged apps' widgets blank. x910-apps=2 (CoreServices) → GD never foreground (display link idle, black + music). apps=3 (bind over Measure.app) → not registered. Helper LaunchServices registration (regapps, even with coreservices entitlements) → lsd refuses. r52 bindfs vget fallthrough → widgets still blank (reverted). use15 menu offers both (entry 4 widgets, entry 5 GD).
- **Perf (perf9/perf10b, sheng-diag=1 frames.trace + rounds/prof/frametrace.py):** compositor frames wait for GPU completion (median 6 ms, p90 33 ms) while their own passes take ~0.6-2.7 ms; recording/submit are cheap. Suspect waits on other processes' GPU work / IOSurface dependencies, not GPU power.
- Synthetic helper taps do not hit the rotated canvas (any touchrot); in-game navigation (OK/Play) needs the owner.

**Why:** a round was wasted on the battery guard, and problems.log persistence misled one analysis. **How to apply:** check battery first, read only the last `=== pid` part, and use status/dump lines to tell "not drawing" from "drawn but not shown". Related: [x910-gpu-plugin-packaging](x910-gpu-plugin-packaging.md), [x910-menu-default-rule](x910-menu-default-rule.md).
