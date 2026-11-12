# x910-addon-truncate

> Kernel addon installer did not truncate files; a shorter launchd cache over a longer one broke every boot ("No service cache")

2026-11-06: after rot1 installed a launchd cache 47 bytes longer (backboardd env var), every later boot (r17/r32/r34, use4 included) died at ~90 s: `pid 1 exited -- exit reason namespace 7 ... No service cache`. Cause: the kernel addon installer (UniXNU zzy-native-gpu-addon-mount, native_gpu_addon_write in kern_exec.c) opened with O_TRUNC through vnode_open, which did not shorten the file, so the new cache kept the old tail. Found by backing up the SHNGDATA store (`rounds/backup27_store.py`), rebuilding the Data disk on the Mac (`rounds/build27_data_image.py` seed + store) and mounting it read-only: `ngpu/xpc/launchd.plist` = app4's bytes + 212 stale bytes.

Fix: device patch `zzzzzzzzzzzzzzz-x910-addon-truncate.patch` (VATTR_SET va_data_size) from kernel r36. Any kernel without it (r17 = old use4) re-corrupts files whenever the last installed addon had a longer copy, so the use state must run a fixed kernel.

**Why:** two hours lost suspecting kernels; the Data store is the only state that survives rounds.
**How to apply:** when a regression survives kernel changes, rebuild and mount the Data disk first. Keep launchd-cache-changing addons (job env) in mind. Related: [x910-ipados27-lessons](x910-ipados27-lessons.md), [x910-menu-default-rule](x910-menu-default-rule.md).
