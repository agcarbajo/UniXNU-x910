# x910-gpu-plugin-packaging

> How to ship a locally rebuilt Metal plugin to the X910 (in-place swap), the boot-arg length limit, and what GL/GLIR findings mean

2026-11-07 findings while adding OpenGL ES to the iPadOS 27 port:

- **Ship a rebuilt NativeAdrenoMetal.bundle by swapping it in place** into metal1's base addon: `rounds/inplace_base.py BUNDLE OUTDIR`, then use OUTDIR as the base addon for make-x910-wifi-addon27.py. Adding the bundle as a PREFIX DIR pair (files moved to the end of the addon, libvulkan 0644) left boots with no IOAcceleratorES service (gl3, gpud3). Some boots still lose the GPU service intermittently (wid2: 3 of ~12 boots that day); rerun before blaming a change.
- The plugin build (`build-adreno-metal-plugin.py --target ios27 --no-replay`) only copies the prebuilt Turnip; rebuild Turnip with `build-turnip-darwin.py --target ios27` after Mesa patches (record patches in scripts/data/adreno-compiler-inputs.json).
- **Loader limit: an entry's `args` must be ≤1023 bytes** or the loader says "Bad Buffer Size" and stays in its menu out of adb reach (gl2; owner had to force TWRP with Power+VolDown then Power+VolUp). round.sh now refuses longer menus; drop `sheng-buttons=1`, `x910-battery=1`, `x910-touch-delay=30` in test menus.
- OpenGL ES works with kernel `x910-gles=1` + frontend answers (gl4). The GL renderer's app shaders arrive as Apple's **GLIR** (not LLVM bitcode): drawing GL apps (Geometry Dash) needs a GLIR compiler — large project. Depth render targets must be made without the renderer's swizzle (frontend 084fe0b).
- `sheng-tum=l` (linear surface passes in sysmem) and `sheng-tum=s` do not improve launch fps; GPU bandwidth levers have all failed, latency (dcvs=3) helped.

**Why:** a day was lost to the appended-bundle failure and the args limit. **How to apply:** use inplace_base.py for any plugin test, keep menus short, and compare launch rounds with `rounds/flipcmp.py`. Related: [x910-gpu-lessons](x910-gpu-lessons.md), [x910-menu-default-rule](x910-menu-default-rule.md), [x910-ipados27-lessons](x910-ipados27-lessons.md).
