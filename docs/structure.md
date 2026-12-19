# Repository structure

| Path | Contents |
| --- | --- |
| `porting.toml` | Subsystem inputs, findings, evidence and next actions |
| `board.toml` | Device configuration and component selection |
| `feeds.toml` | Pinned SoC source |
| `unixnu.lock` | Resolved source revisions written by `unixnu fetch` |
| `configs/x910_ipados27_minimal_defconfig` | Device kernel settings |
| `dts/x910.dts` | Memory, CPU selection and peripheral configuration |
| `patches/xnu-12377/series` | Board patches to XNU, applied after the SoC and OS series |
| `patches/components/` | X910 changes to the shared UniXNU repositories, as patch series against their upstream commits |
| `proprietary-files.txt` | Firmware input paths (no binaries are carried) |
| `package/` | Device drivers, policy and probes linked into the kernel (Iris, FastRPC, battery, touch, GPU power, cpufreq) |
| `display/`, `storage/` | Display, keystore and source-storage objects built by the device scripts |
| `drivers/` | Device forks of ShengUfs and RamBlock, Ath12kWifi integration |
| `scripts/` | Device build scripts (storage archive, legacy display, GMU votes, hexfs pack) |
| `tools/x910-helper/` | Userland test and maintenance helper (remote control, app sync, log reader, decode tests) |
| `tools/x910-apple-compat/` | Injected arm64e compatibility dylib for Apple Services (AMS/Store/AuthKit hooks, sandboxed Mesa shader cache) |
| `tools/x910-anisetted/` | Native arm64e loopback (`127.0.0.1:6969`) ADI/Anisette daemon built against external clean-room `apple-auth` + MbedTLS |
| `tools/x910-sapd/` | Native arm64e loopback (`127.0.0.1:8099`) SAP 200 HTTP request signer built against external clean-room `apple-auth` + MbedTLS |
| `tools/x910-vtdecoder/` | VideoToolbox `H8.videodecoder` plug-in for the Iris driver |
| `tools/host/` | Host tools: TWRP/ADB transport (`gb_runner.py` for GalaxyBoot), ESP and root installers, ADT preparation, log and report readers |
| `menus/` | DarwinBoot menu configurations (`unixnu.toml`), one per test round and use state |
| `loader/` | DarwinBoot arm64e build variants (`q1`-`q3` quiet, RAM window) |
| `uefi/` | X910 sources and patches for the Mu-Silicium UEFI (UFS boot, clocks, SMMU, menus) |
| `rounds/` | Hardware test rounds: build, seal, install, boot, pull logs, restore; research notes per front |
| `docs/notes/` | Condensed findings and rules learnt per subsystem |
| `docs/history/` | Dated bring-up reports (mostly Spanish), from the first UEFI build to iPadOS 27 |
| `legacy/` | iPadOS 17 device profile and early experiments |
| `tests/host/` | Host unit tests of the early UEFI and loader tools |
