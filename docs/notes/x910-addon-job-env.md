# x910-addon-job-env

> Test addons must carry the use state's launchd env (backboardd CA_MAIN_DISPLAY_ORIENTATION=1, iconservicesagent CI_ENABLE_METAL_GPU=1) or perf A/Bs are invalid

2026-11-08: every use addon was built with X910_JOB_ENV giving backboardd `CA_MAIN_DISPLAY_ORIENTATION=1` and iconservicesagent `CI_ENABLE_METAL_GPU=1`; the test addons built that day without it (gd1a, perf12a/b, perf14a, perf16a) composited the whole screen rotated, and the compositor's commit→complete went from ~5 ms to 40-50 ms. A whole day of A/B rounds compared that, not the kernel/plugin changes. make-x910-wifi-addon27.py now has both as its default.

**Why:** a missing env var looked like a regression in r55/gl22-gl25 and wasted ~6 rounds of bisecting.
**How to apply:** before an A/B, diff `wifi-addon.json` `launchd_cache.job_environment` of both addons (and the menus' args); bisect build inputs, not just code. Related: [x910-gpu-plugin-packaging](x910-gpu-plugin-packaging.md), [x910-gl-gd-debug](x910-gl-gd-debug.md).
