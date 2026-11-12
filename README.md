# UniXNU x910

Device support for the Samsung Galaxy Tab S9 Ultra Wi-Fi, model `SM-X910`,
codename `gts9uwifi`, with Qualcomm SM8550. The device profile selects
[UniXNU-sm8550-common](https://github.com/UniXNU/UniXNU-sm8550-common) and
reuses the sheng ([UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng),
same SoC) board work where the X910 hardware matches. The maintained target is
iPadOS 27.0.1 build 24A446 with the iPad Pro 13-inch `iPad17,3` (`j820ap`)
identity; the iPadOS 17 bring-up that came first is kept under `legacy/`.

Work in progress. The tablet boots to the Home Screen on a source-built XNU
and is used day to day; see [Status](#status) for what works and what does not.

## Status

| Area | State |
| --- | --- |
| UEFI (Mu-Silicium fork on `boot`) | Works: UFS, GOP, Power key, native menus; ESP on UFS (512 MiB) |
| Loader | DarwinBoot arm64e, quiet `q3` variant, 12 GiB window across the UEFI RBIN reserve |
| Kernel | Source XNU 12377 (arm64e, PAC), 8 CPUs, Edge scheduler with X3 preference, cpufreq governor |
| Storage | ShengUfs X910 fork: verified root on `ipadosroot` (GPT 37), persistent Data, never `userdata` |
| Display | GOP hand-off, 1848x2960 at 120 Hz, sRGB, backlight curve, 239 ppi dot pitch |
| GPU | Adreno 740 (Adreno740 + AdrenoMetal): Metal, OpenGL ES, Core Animation on the GPU, widgets, icons |
| Touch | Goodix GT9916 over GENI I2C/GPI DMA, 1 ms polling while touched, system gestures |
| Wi-Fi | WCN7850 (Ath12kWifi), WPA2, Safari and App downloads |
| Audio | Speaker through the sheng audio plug-in (`x910-audio=1`) |
| Battery | SM5714 fuel gauge, charging, battery level in the status bar |
| Rotation | FastRPC + hexagonrpcd + SSC accelerometer, automatic rotation |
| Video | Qualcomm Iris (VPU 3.0) H.264 hardware decoder + VideoToolbox plug-in; YouTube 1080p60 in Safari |
| Apple services | FairPlayIOKit kext, software keychain, anisette; `fairplayd` exits, so App Store and Music do not work |
| Not started / open | Bluetooth, cameras, S Pen, passcode, 4K/HEVC/VP9/AV1 decode, 16 GiB RAM window |

The use configuration at the time of this snapshot is **use28**: kernel r106,
menu v193, ADT bl13, addon `iris10a` (see
[docs/notes/x910-menu-default-rule.md](docs/notes/x910-menu-default-rule.md)).

## Structure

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
| `tools/x910-vtdecoder/` | VideoToolbox `H8.videodecoder` plug-in for the Iris driver |
| `tools/host/` | Host tools: TWRP/ADB transport, ESP and root installers, ADT preparation, log and report readers |
| `menus/` | DarwinBoot menu configurations (`unixnu.toml`), one per test round and use state |
| `loader/` | DarwinBoot arm64e build variants (`q1`-`q3` quiet, RAM window) |
| `uefi/` | X910 sources and patches for the Mu-Silicium UEFI (UFS boot, clocks, SMMU, menus) |
| `rounds/` | Hardware test rounds: build, seal, install, boot, pull logs, restore; research notes per front |
| `docs/notes/` | Condensed findings and rules learnt per subsystem |
| `docs/history/` | Dated bring-up reports (mostly Spanish), from the first UEFI build to iPadOS 27 |
| `legacy/` | iPadOS 17 device profile and early experiments |
| `tests/host/` | Host unit tests of the early UEFI and loader tools |

## Build

From a [UniXNU](https://github.com/UniXNU/UniXNU) checkout at the base commit
listed in [patches/components/README.md](patches/components/README.md), with
the component patches applied and this repository beside it:

```sh
python3 unixnu defconfig x910_ipados27_minimal_defconfig -D ../UniXNU-x910 --os 27
python3 unixnu status -D ../UniXNU-x910 --os 27 --json
python3 unixnu build kernel -D ../UniXNU-x910 --os 27
```

- `UNIXNU_UNIQUE_CHIP_ID` is the platform seed of the device. It is baked into
  the ADT and stays out of every repository.
- The kernelcache, trust caches and OS volumes come from the IPSW the OS
  profile pins. Apple images, keys, the Samsung ZAP/ADSP/VPU firmware and the
  owner signing key for the verified root are local inputs; none are here.
- A kernel is sealed with its menu arguments, then installed with the use
  scripts (`rounds/make-use28.sh KERNEL`, `rounds/restore-use2.sh`), which
  write only the ESP and `ipadosroot` from TWRP with readback checks.
- Host tools that talk to the tablet read its ADB serial from
  `X910_ADB_SERIAL`.

The packaging flow of sheng (`scripts/package.sh`, GitHub Actions) is not yet
ported: the X910 images are still assembled by the round scripts.

## Safety

The historical host and round scripts include device writes and partition operations.
They were written for a particular tablet and local directory layout; inspect and
adapt them before use. Back up and verify the device and partition layout first.
Test rounds should restore the approved use state before the tablet is left idle.

## Documentation

- [Porting record](porting.toml)
- [Component patches](patches/components/README.md)
- [Notes per subsystem](docs/notes/)
- [iPadOS 27 progress](docs/history/ipados27-progress.md) and
  [latest handoff](rounds/HANDOFF-20261111.md)
- UniXNU: [device repository specification](https://unixnu.com/porting/device-repository),
  [building](https://unixnu.com/building), [component catalog](https://unixnu.com/reference/components)

Related ports of the same tablet:
[Ubuntu](https://github.com/agcarbajo/ubuntu-galaxy-tab-s9-ultra),
[postmarketOS](https://github.com/agcarbajo/postmarketos-galaxy-tab-s9-ultra),
[Ubuntu Touch](https://github.com/agcarbajo/ubuntu-touch-galaxy-tab-s9-ultra).
