# X910 catalog compatibility review, 12 December 2026

The test target is the original App Store Today and Music Home feeds
on the SM-X910 with iPadOS 27.0.1 (24A446), signed out. A populated
feed must be visible in each app. Login, redownloads, new purchases,
execution of purchased apps and subscriber playback are separate tests.

## What changed since the November report

[PR 85](https://github.com/agcarbajo/UniXNU-x910/pull/85) described
the early exit of fairplayd.A2. The GitHub main branch at bd6a0a8
has 44 later commits. The working branch has another 22 commits
through c6601d4 and uncommitted changes. The [November Actions
source audit](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43346091009)
predates those local measurements. The December device tests ran on
the Mac with the pinned USB target, authenticated helper and OBS.

The corrected media job policy makes the original services available
even with the fresh Data seed. In the iTunes-first trial, fairplayd.A2,
adid, amsengagementd, storekitd, amsaccountsd and itunescloudd were
running at the final checkpoint. Earlier two-way Mach delivery and
IOKit startup observations do not establish that the higher-level
hardware information call succeeds. The latest native UI shows a
connection error. See the [device measurements](STATUS.md).

## Comparisons and decisions

| Reference | What the source establishes | Relevance to X910 |
| --- | --- | --- |
| [XBAKUX, Xiaomi 17 Pro Max](https://nitter.gq/XBAKUX2/status/2128336059868041703) | The author reported initial custom UI, then catalog display and later account and download success. The author describes a 27.2 vs 27.0 mismatch. The [earlier account](https://www.reddit.com/r/hackios/comments/1xyiv5m/messages_xiaomi_17_pro_max/) predates those claims. | No matching published implementation was established. Check our actual files against the known 24A446 source. The posts do not independently verify Music. |
| [Switch architecture](https://github.com/brunostjohn/ios-on-switch-lmao/blob/ba7e0fb06767/docs/how-it-works.mdx) | Native XNU 12377 on Tegra X1+, with Hekate boot, translated arm64e instructions and board-specific drivers. Its [support list](https://github.com/brunostjohn/ios-on-switch-lmao/blob/ba7e0fb06767/docs/what-works.mdx) still excludes Apple services at the reviewed revision. | The later [redownload](https://x.com/brunostjohn/status/2131181738915135845) and [Music](https://x.com/brunostjohn/status/2131394865762058719) demonstrations are separate from that support list. No matched release or signed-out trace. No Tegra initialization code imported. |
| [ASoftware 0.1.8](https://github.com/alpersamur3/asoft-ios-android/releases/tag/v0.1.8) and [0.1.9.2](https://github.com/alpersamur3/asoft-ios-android/releases/tag/v0.1.9.2) | The S25 Ultra ran iPhone18,2 24A446 with public Today and Search. The latter release retains the previous iOS 27 engine. Android supplies networking and hosts [XNU and a separate signing service](https://github.com/alpersamur3/asoft-hosted/tree/af739c6c98c68dc20a7429ae6aa9293ef10efcaf). | Control for visible tabs, separate web connectivity and graphics tests. The hosted service stack differs from original Apple services on bare metal. No confirmed login or purchases. |
| [OneiOS S24](https://github.com/akshaynexus/OneiOS/blob/645671bc711e/docs/userland.md) | 24B156 prewarm canceled and the device log included a local-account storefront warning in itunescloudd. The proposed follow-up had host validation. [S23 PR 195](https://github.com/akshaynexus/OneiOS/pull/195) has a short physical UI test of Android KGSL. | Measure itunescloudd during Music and distinguish prewarm, local-account fallback and StoreKit. Avoid applying Android KGSL code to native Adreno740. |
| [HakiOS experiment](https://github.com/oosexgang/hakios-xnu-kernel/commit/be9b21072839ba74121492b1f0a78af6612a8563) | A project commit reports catalog rendering using a separate signing implementation. [General documentation](https://hackios-web.vercel.app/en/docs) and the [December article](https://korben.info/en/hakios-boot-real-ios-android-smartphone.html) have different scope. | Catalog browsing is narrower than Apple services support. No replacement signing, account, identity or licensing code adopted. |

The [project tracker](https://hackios.appaiproxy.com/?tab=repos)
and [project directory](https://hackiosx.dev/projects) provide leads.
[Scion](https://github.com/Scion-Project/scion-kernel/tree/2e4f96259a29)
explicitly excludes these services. [ios-sweet](https://github.com/dipa-studio/ios-sweet/tree/45263bee51df)
lacks Wi-Fi and the store. [Open Mapple](https://github.com/open-mapple/manifest/tree/52602bca8c75)
documents a build manifest. None provided a matching working control.

## Upstream review

* The [UniXNU profile](https://github.com/UniXNU/UniXNU/blob/7b1237932be1/profiles/os/ipados-27.0.1-24A446/profile.toml)
  and the local OS block match, including XNU 12377.121.6 at ac9718fb.
  The committed prelink roots match. The local build adds FairPlayIOKit.
  The local and upstream histories diverged. The comparison used the
  actual [component bases](../../patches/components/README.md) and file
  contents. Of 68 local common XNU patches, six differ and upstream
  has 11 additional patches. This count excludes device-specific patches.
* The [upstream directory fix](https://github.com/UniXNU/UniXNU/commit/edd7affd82c931a91c8aa2ecd16d9bdbee2b13d1)
  addresses premature end of directory in a union mount. Our compiled
  source tree already contains the [X910 equivalent](../../patches/xnu-12377/zzzzzzzzzzzzzzzzzzz-x910-union-readdir-eof.patch).
  No duplicate patch was applied. No device identity or filesystem
  identity changes were made.
* [AppleKeyStoreState PR 2](https://github.com/UniXNU/AppleKeyStoreState/pull/2)
  targets negative macOS per-user handles. There is no measured iPadOS
  catalog dependency on those handles. The X910 working source differs
  from the bare submodule pin and already includes the November software
  wrapping changes. The software store lacks hardware-backed protection.
* The [SM8550 reference](https://github.com/UniXNU/UniXNU-sheng/blob/632d260efe31/porting.toml)
  describes a PMIC counter without reliable wall time. The X910 tests
  synchronise UTC in RAM and require a public HTTPS response. The
  [ShengUfs changes](https://github.com/UniXNU/ShengUfs/commit/78082a611c87c771e7324c1ab845ad6bf28e2a47)
  address Wi-Fi DMA allocation. A missing route during startup was
  observed on X910. Once online, the HTTP errors persisted. No foreign
  DMA, storage bounds or partition configuration were applied.
* The [Mesa Darwin change](https://github.com/UniXNU/UniXNU/commit/edbf64a4ab98c83600797c5803b76dccf0125fd2)
  applied to isolated copies of both X910 Mesa translation units.
  The original and revised objects compiled for arm64e with the existing
  iOS build commands. Symbol comparison confirmed the memory query
  changed from sysconf to sysctl. The library was not linked or installed.
  The working Safari test does not reproduce a WebKit GPU allocation error.

## Afternoon checks on 12 December (Madrid)

* A [OneiOS fork](https://github.com/Alotananah2/OneiOS-with-fixed-cellular-/commit/87ea939759a4fb63a56b1770e3cd0f69e06c59d0)
  corrected the choice of a 24B156 kernel for a 24A446 cellular image.
  The X910 uses another builder. For each of the ESP backup, the responsive
  clean boot candidate and the locationd trial, 32 of 33 Mach-O fileset
  UUIDs match the SHA-256-pinned 24A446 kernelcache. Only the source-built
  kernel differs. FairPlayIOKit also matches the stock bundle version,
  personalities and dependency declarations. UUIDs establish provenance
  without validating relocated call targets or every byte. The prelink
  report still lists two missing references and 24 stubbed calls, unchanged
  from the control. Neither list names FairPlayIOKit directly.
* [UniXNU #366](https://github.com/UniXNU/UniXNU/pull/366) and
  [sheng #178](https://github.com/UniXNU/UniXNU-sheng/pull/178) merged.
  The first describes a macOS 27.3 lock inversion between reachability
  and a state dump. We have no corresponding iPadOS stack. The second
  used the Xiaomi Wi-Fi and DMA configuration with
  [Ath12kWifi #18](https://github.com/UniXNU/Ath12kWifi/pull/18) and
  [ShengUfs #15](https://github.com/UniXNU/ShengUfs/pull/15).
  [ShengUfs #16](https://github.com/UniXNU/ShengUfs/pull/16) changes UFS
  DMA and completion waits. No X910 storage or address-map changes were
  made. The HE MCS patch merits a separate packet-loss test if out-of-range
  MCS values are measured here. No such observation accompanies these
  completed HTTP exchanges.
* [XnuPrelink #10](https://github.com/UniXNU/XnuPrelink/pull/10) removes
  personalities that reference drivers outside the retained set. The
  prior X910 candidate already had zero such targets among 66 personalities.
  No pruning was needed.
* The [S24 notes](https://github.com/akshaynexus/OneiOS/blob/645671bc711e/docs/userland.md#L300-L312)
  report a prewarm cancellation and a delayed SQLite open. In the clean
  X910 locationd round, jetpackassetd completed four network 200 tasks
  while App Store showed its welcome UI. The result does not identify
  the assets or establish successful prewarm. The OneiOS main revision is
  still 645671bc. See also the [developer reply](https://github.com/akshaynexus/OneiOS/issues/218#issuecomment-7584354841).
* The new [ASoftware Android change](https://github.com/alpersamur3/asoft-ios-android/pull/988)
  addresses SurfaceFlinger on Android 16. The hosted engine remains at
  af739c6c. Its [author's reply](https://github.com/alpersamur3/asoft-ios-android/issues/775#issuecomment-7593410364)
  distinguishes browsing from account and download support. Switch main
  remains at ba7e0fb0 and HakiOS common at f6255b62. The
  [Xiaomi discussion](https://nitter.gq/XBAKUX2/status/2128336059868041703)
  was readable through a mirror. A matching public release was not found
  in the repositories, issues and forks reviewed. Some direct X posts
  were inaccessible. The developer demonstrations remain separate from
  independently reproducible X910 results.
* The hardware-backed UID described in [Apple Platform Security](https://support.apple.com/en-ca/guide/security/sec59b0b31ff/1/web/1)
  is bound during manufacture. X910 has a software key store. On the
  running port, AppleCredentialManager and AppleSEPManager had zero
  service matches while AppleKeyStore, IOAESAccelerator and FairPlayIOKit
  each had one. AppleSEPCredentialManager is the stock bundle providing
  the AppleCredentialManager class. Neither those differences nor the
  developer reports identify the specific dependency of AMS error 12.

## Additional working-device reports and full-volume check (12 December, 16:22 CET)

The new search covered README matches in 112 public repositories and
a focused check of recent commits, issue/PR listings, release notes and
forks for 14 projects. Many are forks or refer to unrelated apps. Treat
the counts as search coverage only. No public XBAKUX implementation
matching the Xiaomi 17 Pro Max demonstration surfaced in these searches.

| Public record | Reported native result | Difference from the X910 test |
|---|---|---|
| [Xiaomi 13, Kerfand](https://github.com/Kerfand/UniXNU-fuxi/commit/a9442979e46347c80ff27868eb6afadc442073f5) and [round notes](https://github.com/Kerfand/UniXNU-fuxi/blob/9027d98ca49289dbb33c6110e744b0c7ce9c467f/HANDOFF-fuxi-ios27.md) | The developer reports App Store sign-in, installation and running third-party apps on the phone. Same SM8550 and Adreno 740. | Its [iPhone18,3 24A446 profile](https://github.com/Kerfand/UniXNU-fuxi/blob/9027d98ca49289dbb33c6110e744b0c7ce9c467f/os-profiles/ios-27.0.1-24A446-v57ap/profile.toml) matches XNU 12377.121.6 at ac9718fb. The service path uses an injected compatibility layer and a separate signer. The notes about a wait in akd concern password verification. There is no matching original signed-out setup trace for either app. |
| [Xiaomi Pad 5, nabu](https://github.com/buhuo666/xiaomi-pad5-nabu-ipad-os/blob/027b0ab7e8a84c53e914229579c099f2a006bf79/README.md#L30-L36) | The project reports sign-in and browsing on the tablet. | iPadOS 16.5 (20F66), SM8150. The report does not distinguish the signed-out state or establish Music Home. |
| [RedMagic 10 Pro, NX789J](https://github.com/GIT-LINCC/nx789j-hakios-ios26/releases/tag/v58-wave53) | The project describes App Store apps on iOS 26.6.2. | 23G90, SM8750 and a modified protection path. No code imported. |
| [HackiCloud](https://github.com/SuperProgramer64/HackiCloud#optional-app-store-catalog) | Optional anonymous catalog in a port using a Mac bridge. | External service dependency. No matching independent validation of original X910 services. |
| [OneiOS #274](https://github.com/akshaynexus/OneiOS/pull/274) | Open performance work for the S24 Ultra. | No signed-out catalog result in the PR description. |

The Xiaomi 13 [lightweight policy](https://github.com/Kerfand/UniXNU-fuxi/blob/9027d98ca49289dbb33c6110e744b0c7ce9c467f/package/BootWatchdogPolicy.c)
lists fairplayd.A2 among disabled jobs and also supports explicit overrides.
This does not establish which jobs ran on that phone. Comparing profile
root lists by bundle ID, the only Xiaomi-only entries are AppleUSBXDCI,
AppleUSBDeviceMux and IOUSBDeviceFamily. The X910-only entry is
IOHIDEventDriver. The comparison covers configured roots, not all loaded
drivers or user services. No USB driver or policy was copied.

The X910's pinned SHNGROOT v2 manifest and four 24A446 objects were
verified read-only in TWRP. Independent host and tablet SHA-256 runs
matched all four pinned digests. Both complete OS (9,613,344,768 bytes)
and SystemOS (6,016,729,088 bytes) images and their two verification
tables match. The check used only the manifest and named extents within
the iPadOS 27 root slot after the layout and model checks. No system
image or user data was transferred from the device. It rules out a
mixed backing image in these two volumes. The kernel, add-on, union
mounts and volatile configuration are separate surfaces.

## Data ownership and updated references (12 December, evening)

The [upstream seed generator at 46e73313](https://github.com/UniXNU/UniXNU/blob/46e733132a52b16fb92f12802cfbe244814e6f2b/scripts/make-data-seed.py#L55-L71)
is byte-identical to the local script used in November. The target image
has ownership disabled during creation. Directories get their permission
bits, and regular files are copied using
[shutil.copy2](https://docs.python.org/3/library/shutil.html), which
does not preserve POSIX owners or groups. A fresh comparison attached
both the stock image and the exact unpacked seed as read-only APFS with
owners enabled. It checked the read-only flag and global permissions on
each mount before sampling metadata. For example, the stock Keychains,
networkd, installd and wireless directories have owner/group pairs
64/0, 24/24, 33/33 and 25/25, respectively. The Mac reported 501/20
for all four on the seed. All four modes are 0755 in both images.
No account or file contents from those directories were examined.

**The Mac's stat result is not the stored owner.** A second check used
the inode numbers of 29 fixed directories from the mounted local seed,
then read only their inode attributes from checksummed APFS leaf nodes
in the original packed image. The root has 501/20 on disk, but all 28
selected subdirectories have 99/99, including the four above. The
directory types and modes matched the read-only mount. The check
required a single consistent set of attributes for each selected inode.
It does not establish a general mapping for arbitrary APFS images.
On the X910, the pre-launchd check also found 501/20 only at the root,
and none of the other 21 selected entries matched 501/20 or the stock
owner/group. Their mode bits all matched. The first two candidates
correctly made zero ownership changes.

A broader host comparison, excluding hidden directories and protected
data subtrees, found an owner or group difference in 174 directories,
46 regular files and one symlink. It excluded objects absent from the
reference. This is a property of the seed before boot. An iPadOS
daemon can set ownership itself or a mount can present different metadata.
The physical trial checks separately for those possibilities before
launchd. The source-built X910 calls the watchdog policy after mounting
Data. Its existing fchown targets disabled.plist alone.

The non-Ethernet Wi-Fi registry path in
[Kerfand's WifiNet.cpp](https://github.com/Kerfand/UniXNU-fuxi/blob/9027d98ca49289dbb33c6110e744b0c7ce9c467f/package/WifiNet.cpp#L1476-L1493)
and X910's package/WifiNet.cpp publish the same en0 interface name, unit,
built-in and primary flags. No device addresses were copied. The Xiaomi
Wi-Fi stack also has other code paths. That source comparison does not
prove what the running phone uses.

The [latest ASoftware notes checked](https://github.com/alpersamur3/asoft-ios-android/blob/b8dd632ee299ec1f816bc71265bc40c5a3ce5420/README.md#L181-L182)
still separate browsing from sign-in, downloads and purchases.
[OneiOS #189](https://github.com/akshaynexus/OneiOS/issues/189#issuecomment-7647139488)
contains a contributor's comment on catalog expectations. The
[huanmeng project](https://github.com/kinghaonan/unixnu-huanmeng)
is a macOS 27.3 playback comparison. No matching 24A446 signed-out
iPadOS Music result was established.

### Raw inode and directory policy cross-check

The host check matched only directory inode numbers selected on the
locally unpacked, pinned seed against APFS filesystem leaf records. The
[Apple File System Reference](https://developer.apple.com/support/downloads/Apple-File-System-Reference.pdf#page=74)
defines separate owner, group and mode fields. Repeated records had to
agree. The later check matched 36 directories with consistent attributes,
including db/fpsd. This inspection covered the initial seed alone. No
persistent overlay was read.

Apple's [files build rules](https://github.com/apple-oss-distributions/files/blob/5fc07dd6ecbaa178fff2431dc99e4dffd611ea2d/Makefile#L45-L79)
apply the common hierarchy, followed by
[hierarchy.not_sim](https://github.com/apple-oss-distributions/files/blob/5fc07dd6ecbaa178fff2431dc99e4dffd611ea2d/hierarchy.not_sim)
and the [iOS-specific entries](https://github.com/apple-oss-distributions/files/blob/5fc07dd6ecbaa178fff2431dc99e4dffd611ea2d/hierarchy.ios).
The generic definition for db/fpsd specifies 265/265. The iOS definition
uses 501/501 and mode 0750, exactly as observed on the mounted 24A446
volume. The two sources agree on the other four selected service
directories too. Of all 23 sampled directories, 13 matched this public
source snapshot, nine had a different group or mode, and one was absent.
The running build's own stock image remains the authority for the test.
No ownership or mode was inferred from another port.
