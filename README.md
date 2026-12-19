# UniXNU x910

Device support for the Samsung Galaxy Tab S9 Ultra Wi-Fi, model `SM-X910`,
codename `gts9uwifi`, with Qualcomm SM8550. The device profile selects
[UniXNU-sm8550-common](https://github.com/UniXNU/UniXNU-sm8550-common) and
reuses the sheng ([UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng),
same SoC) board work where the X910 hardware matches. The maintained target is
iPadOS 27.0.1 build 24A446 with the iPad Pro 13-inch `iPad17,3` (`j820ap`)
identity; the iPadOS 17 bring-up that came first is kept under `legacy/`.

Work in progress. The tablet boots to the Home Screen on a source-built XNU
and is used day to day; see [Hardware compatibility](#hardware-compatibility) for what works and what does not.

## Hardware compatibility

| Component | Status | Summary |
|---|---:|---|
| UEFI | ✅ | UFS, GOP, Power key and native menus; 512 MiB UFS ESP |
| iPadOS boot | ✅ | Source-built XNU reaches the Home Screen on the development tablet |
| CPU | ✅ | Eight CPUs, Edge scheduler, X3 preference and frequency governor |
| Storage | ✅ | X910 ShengUfs fork, verified root and persistent Data |
| Display | ✅ | 1848×2960 at 120 Hz, sRGB and backlight control |
| GPU | 🟡 | Adreno 740 acceleration, Metal and OpenGL ES; some Core Image glyphs render transparent |
| Touchscreen | ✅ | Goodix GT9916 multitouch and system gestures |
| Wi-Fi | ✅ | WCN7850, WPA2 and web access |
| Speakers | ✅ | Speaker output through the sheng audio plug-in |
| Battery telemetry | ✅ | SM5714 battery level in the status bar |
| Charging | 🟡 | Charging works, but speed and power delivery need further testing |
| Rotation | ✅ | Accelerometer through FastRPC, hexagonrpcd and SSC (`com.apple.locationd` enabled in persistent `BootWatchdogPolicy`) |
| Video decoding | 🟡 | Iris H.264 decoding supports Safari YouTube 1080p60; 4K, HEVC, VP9 and AV1 are not yet supported |
| Apple services | 🟡 | Apple Account 2FA sign-in with persistent session (`sheng-data-persist=2`), App Store & Apple Music catalog browsing, free app license acquisition, and first-tap App Store `.ipa` download & installation verified on hardware (`ChatGPT` 374.1 MB, `TikTok` 1.17 GB). FairPlay hardware DRM boundaries are preserved without bypass (`EBADEXEC=85` launching `cryptid=1` apps; `5116`/`5115` and `FairPlayIOKit -42651` on encrypted Apple Music playback). See [Apple services status](rounds/apple-services/STATUS.md) and [2026-12-19 report](docs/history/appstore-applemusic-20261219.md) |
| Power and volume buttons | ✅ | Physical button controls work |
| USB host | ❌ | Not yet validated on iPadOS |
| USB-C DisplayPort | ❌ | External video not yet validated on iPadOS |
| microSD | ❌ | Card access not yet validated on iPadOS |
| Fingerprint reader | ❌ | Not yet validated on iPadOS |
| Keyboard cover | ❌ | Not yet validated on iPadOS |
| Microphones | ❌ | Not yet validated on iPadOS |
| Suspend / resume | ❌ | Not yet validated on iPadOS |
| Ambient light sensor | ❌ | Automatic brightness not yet validated on iPadOS |
| Bluetooth | ❌ | Not yet working |
| Cameras | ❌ | Not yet working |
| S Pen | ❌ | Not yet working |
| Passcode | ❌ | Not yet working |
| 16 GiB RAM window | ❌ | Not yet available |

✅ working on the physical tablet · 🟡 experimental or partially validated ·
❌ unavailable

These results describe the development SM-X910 and individual test builds;
see the [subsystem notes](docs/notes/) and [latest handoff](rounds/HANDOFF-20261111.md)
for evidence and limitations.

The current hardware-verified GalaxyBoot configuration is tracked in
[menus/galaxyboot-xnu-ipados27-round4.toml](menus/galaxyboot-xnu-ipados27-round4.toml)
(`EFI/GalaxyBoot/xnu.toml`, default entry `ipados27-test`, `sheng-data-persist=2`,
with `x910-sapd`, `x910-anisetted`, and `libx910-apple-compat.dylib`). The earlier
DarwinBoot use configuration was **use28**: kernel r106, menu v193, ADT bl13,
addon `iris10a` (see
[docs/notes/x910-menu-default-rule.md](docs/notes/x910-menu-default-rule.md)).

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

- [Repository structure](docs/structure.md)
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
