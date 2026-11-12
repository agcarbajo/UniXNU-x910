# x910-night-20261105-lessons

> Non-obvious X910 findings of the 2026-11-05 night (Safari union fix, WiFi firmware, WFW1 scan trap, loader return/watchdog, macOS build quirks)

- Safari (V46): SystemOS unioned over OS at "/"; Safari frameworks are symlinks in OS → lookup_traverse_union (no FOLLOW) hit VLNK → getdirentries64 EINVAL / ENOTDIR. Fix ci/x910-union-dir-only.patch (ff2a6d9). Owner confirmed Safari stays open.
- WiFi 17: DDR-range TLV 0x1f made firmware assert earlier (removed, 02a9782). Real fix = linux-firmware official amss.bin (43aadfd3) + canonical m3 + QRD board.bin (owner's pmOS port APKBUILD notes); scan finds ~20 networks, no RDDM. Samsung amss stalls under ath12k.
- Kernel finds wifi-fw.wfw by scanning the raw ESP for the FIRST 'WFW1' block: stale freed clusters shadow a replaced file → zero-fill free space (tools/update_x910_esp_file.py does it; check with tools/x910_esp_wfw_scan.py).
- Loader DarwinBootArm64e.efi (tools/build_darwinboot_arm64e.py): accepts 27 fileset kernels; x910-loader-misc=1 arms misc from UEFI (proven: kernel reports ret=3); x910-loader-wdt=60 → Gunyah bite ~40 s after handoff lands in TWRP (no upload mode, debug_level LOW); 150 s is not honored (~22 s). A refused boot leaves the UniXNU menu waiting forever → loader never refuses without a watchdog request.
- macOS builds: local 17 build ~9 min (~/x910-build/build-local.sh); 27 via upstream ./unixnu with ~/x910-build/bin27 (LLVM 22 unversioned tools, git wrapper for non-cone sparse), dtc/fdtget built from source. ESP free ~33 MB.

- iPadOS 27 log: boot with `sheng-data-persist=2 sheng-log=1` (+ `sheng-data-reset=1` while Data27 store is blank: without it mode 2 "Kept" → >2 GiB seed has no volatile mode → writes wait forever). Read from TWRP: dd 8192 blocks at LBA 233136128 (ipadosroot+64 GiB+256 MiB), decode with UniXNU-sheng-ipados27/scripts/read-sheng-log.py --decode. Only data27/log27 hashes change.
- mount2 result: 27 userland reaches SpringBoard; SpringBoard SIGTRAPs (no display) 3x → devicerecoverytool → launchd "Rebooting to device recovery environment" → unmount panic. Next = GopFramebuffer Legacy display (scripts/build-x910-legacy-display-27.py in the X910 27 profile).

- 27 profile (~/x910-build/27/UniXNU-x910-ipados27): after editing the defconfig ALWAYS rerun `./unixnu defconfig x910_ipados27_minimal_defconfig -D ../UniXNU-x910-ipados27` (effective .config otherwise stale → prelink "lacks required absolute adapter branch"). Display1 = Apple logo; gpu1b = Adreno CP C10ok with Samsung zap (sheng GMU values work: same SoC). Board rows reach the UFS log only with `log-sys=1 log-gpu=1 ...`. Panic screen does not fit in some kernels (8 bytes over) → bands only.
- Metal userland 27 build host needs: glslangValidator (~/x910-build/glslang), glslc+spirv-val (~/x910-build/shaderc/bin), bison 3.8.2 in tree .cache/mesa-tools, rustup 1.98.0 + rust-src (~/.cargo/bin), Mesa patches creating files need "new file mode" with Apple git 2.39. Built in the sheng tree (SoC-generic).

- iPadOS 27 reached the LOCK SCREEN (smp1): needs persistent Data (no sheng-data-reset; lsd rebuilds its DB otherwise), sheng-smp=1 armcpu-spi-ipi=1 armcpu-self-ipi=1, wdt-ping>=900. Owner confirmed touch + buttons work. sheng-fb-bgra=1 fixed pale colors (RGhA double gamma). sheng-cpufreq=3 +40 % frames. Lag = CPU copy of 21.9 MB/frame; sheng-dpu-scanout=2 breaks the X910 UFS fork (SystemOS not ready) — do not use until the DPU SMMU window is fixed. Keep args < 1000 bytes. Installed menu v68 (use1, 1800 s).

**How to apply:** start from these before re-deriving; see docs/ufs-ipados-macos.md and docs/ipados27-x910-plan.md in the DATA workspace. Related: [x910-macos-env](x910-macos-env.md), [x910-partition-authority](x910-partition-authority.md).
