# Native Apple services on iPadOS 27 (X910)

## Hardware-verified App Store downloads, Apple ID 2FA, rotation/perf fix, and Music diagnostics (2026-12-19)

- **Source / host qualification:** `tools/x910-apple-compat/`, `tools/x910-anisetted/`,
  and `tools/x910-sapd/` build cleanly as ad-hoc signed `arm64e` Mach-O artifacts
  (requiring external clean-room `apple-auth` + MbedTLS for the two daemons).
  `storage/tests/test_seed_owners.c` and all 190 `scripts/tests` host unit tests pass.
  Kernel patch `zzzzzzzzzzzzzzzz-x910-vmm-user.patch` expands the `x910_vmm_hide[]`
  list (44 processes), and `zzzzzzzzzzzzzzzzzzzzzzzzzz-x910-apple-compat-inject.patch`
  adds scoped `DYLD_INSERT_LIBRARIES` injection (`x910-no-apple-compat=1` kill-switch)
  and the scoped AMFI call-90 hook.
- **GalaxyBoot deployment (`menus/galaxyboot-xnu-ipados27-round4.toml`):** Booted
  on SM-X910 (`iPadOS 27.0.1 24A446`, `iPad17,3` / `J820AP`, `sheng-data-persist=2`)
  via `tools/host/gb_runner.py` with autonomous `RB_QUICK` return to TWRP and
  clean ESP unmount (`MOUNTED=0`).
- **Device observations (Rounds 4A–4I):**
  - **Performance, graphics & rotation:** Keeping `com.apple.locationd` enabled in
    `storage/BootWatchdogPolicy.c` and pointing `MESA_SHADER_CACHE_DIR` inside each
    app's sandboxed container resolved UI lag, shader-cache denials, and auto-rotation
    in both `ipados27-test` and `ipados27-daily`.
  - **Apple Account 2FA & persistence:** Native sign-in completes with 2FA and the
    account session persists across all reboots under `sheng-data-persist=2`.
  - **App Store downloads (first tap):** Aligning `/buyProduct` `kbsync`, XML `guid`,
    and `?guid=` to the 12-hex Store AMD profile in `x910_compat_store.mm`
    (`gForceAnisetteKbsync = 1`) resolved HTTP 500 errors. Verified on hardware:
    **ChatGPT** (`374.1 MB`, Round 4F) and **TikTok** (`1.17 GB`, Round 4G on first tap,
    `buyResp http=200 failType=none songs=1 kb=1`, `appstored_respawn=0`), both
    persisting across subsequent reboots (Rounds 4H–4I).
  - **Apple Music stability:** Catalog browsing, library, active subscription status,
    and native SAP 200 signing work (`ICSAPSession sign OK in=418 sig=501`). Fixing
    `x910_mescal_fp_init` (`NSInteger type` instead of `id type`) eliminated the
    `SIGSEGV` at `0x1` (`ips_prev=7 -> ips_after=7` across Rounds 4G–4I).
  - **Preserved FairPlay hardware DRM boundaries (no DRM bypass):**
    1. Launching downloaded encrypted App Store apps (`cryptid=1`) fails at
       `posix_spawn` with `NSPOSIXErrorDomain Code=85` (`EBADEXEC`, XNU `mach_loader.c`
       `text_crypter_create`) due to absent Apple FairPlay silicon keys on SM8550.
    2. Encrypted Apple Music playback stops at two FairPlay layers:
       `subPlaybackDispatch` returns `ICStoreServerError:5116`
       (`MZFairplay.guidMidMismatch_message`) with 40-hex `guid` even when
       `/store?hw=<40-hex>` is supplied (and `5115` with 12-hex `guid` due to
       native `fairplayd.A2` `sbsync` mismatch), and HLS `skd://` hits
       `FairPlayIOKit.kext` (`FairPlayUtilities.cpp:44 Assertion failure: status == -42651`,
       `AVFoundationErrorDomain:-11800` / `NSOSStatusErrorDomain:-42651`).
- See [docs/history/appstore-applemusic-20261219.md](../../docs/history/appstore-applemusic-20261219.md).

## Single additional service directory (2026-12-12, 19:43 CET)

The second successful RAM-only ownership test added only
`/private/var/db/fpsd` to the four directories below. The stock
24A446 OS and Apple's iOS-specific hierarchy both specify UID/GID
501/501 and mode 0750. The exact initial seed's directory inode held
99/99. All 23 directory metadata checks matched before launchd.
The kernel restored and verified the owner and group of the five
selected directories with no mode changes. It never listed or read
the contents of the added directory. The helper, boot arguments and
seed were unchanged. The kernel and the clock handoff were the only
changed boot files compared with the four-directory trial.

On the SM-X910, public HTTPS first succeeded at 403 s, 61 s after
the first network sample. Both fresh-process contexts still returned
hardware_info error 12 before and after the app launches. The user
agent device component was present. A2, adid and the identity daemon
kept their PIDs. StoreKit remained absent, both profiles resolved
Spain, and the same five captures had identical 500 and 401 counts
to the four-directory trial. The camera confirmed “Cannot Connect”
on Today, Home, GarageBand search and after the product link. Restoring
these five directory owners fixes a packaging discrepancy on clean
Data. It has not restored the catalogs. Other seed entries remain
outside the scope of this correction.

The isolated build and 190 host tests passed. The controller restored
the initial five ESP files and verified the seed. A separate read-only
check confirmed all six hashes and an unmounted ESP in TWRP at 49 percent.
The verified policy was integrated in local source only. Its guards
exclude the persistent installation. See `storage/X910SeedOwners.h`,
`storage/tests/test_seed_owners.c` and the private local comparison
`appstore-dec10/volatile-mobile-owners-20261212/control-vs-candidate.json`.

## Correct service directory owners on the pinned RAM seed (2026-12-12)

The X910 confirmed the raw APFS pairs on all 22 selected directories
before launchd. The mount root had 501/20. The other 21 directories
had 99/99 as observed from the local seed inode records. The four
service directories changed in this trial are listed below.

| Directory under /private/var | Stock UID/GID restored | Mode preserved |
|---|---|---|
| Keychains | 64/0 | 0755 |
| installd | 33/33 | 0755 |
| networkd | 24/24 | 0755 |
| wireless | 25/25 | 0755 |

The kernel changed ownership through directory descriptors and
immediately read back the expected UID, GID and mode on all four.
No directory listing, credential access, file edits or mode changes
were performed by the adjustment. The branch requires the pinned seed
hash and size, a successful APFS mount, explicit volatile mode, no
disk logging or reset, the RAM driver flag and zero persistence
activity. It is inapplicable to persistent boots and does not change
the packed seed. Host tests exercised mode, symlink, other-device,
wrong-seed, wrong-owner, persistent and partial-operation failures.

The menu, helper, trust bundle, original seed and all device-tree
fields except the time handoff matched the preceding control. The
arm64e build, baseline relink comparison, prelink comparison, seal,
loader simulation and 190 host tests passed. The first public HTTPS
200 came at 407 seconds. The gap from the first local sample was 62
seconds in both trials. The initializers in fresh root and mobile
children returned hardware_info error 12 before and after the
launches. The foreground screens still showed “Cannot Connect” on
Today, Music Home, the GarageBand search and the attempted Apple Books
detail view. Ten network 500 summaries had a setup match in the same
activity, one literal and nine compatible with trailing punctuation.
The cleanup verified the starting ESP files, the initial seed and an
unmounted ESP again. TWRP returned at 50 percent. Private run directory
`appstore-dec10/volatile-stock-owners-20261212`.

## Fresh process controls and seed preflight (2026-12-12, evening)

The original installation seed was generated from a stock OS mount,
but the directory ownership did not survive the copy. The
[metadata comparison](compatibility-20261212.md#data-ownership-and-updated-references-12-december-evening)
distinguishes the POSIX attributes observed on macOS, the local APFS
inode fields and the attributes observed before launchd on the tablet.
The host reported the same 501/20 pair for the root and all selected
subdirectories. The stored seed records use 501/20 for the root and
99/99 for the 28 selected subdirectories.

The first candidate required all 22 selected directories to have either
the expected stock attributes or the original Mac-reported pair. The
check returned EINVAL before making any change. This boot stopped
before app testing. TWRP returned and independent verification confirmed
the five original ESP files and the original seed. The second candidate
distinguished owner, mode and mount failures and scoped possible changes
to four service directories. It matched 501/20 only at the root and
again made zero changes. It served as an unchanged ownership control.

With that second kernel the helper ran the stock initializer in fresh
processes before and after the two app launches. Each child used the
same signed helper and its existing permissions. The mobile child
dropped supplementary groups, GID and UID and re-executed with the
mobile home. Neither child armed the kernel observer or requested a
signature. All four calls failed at hardware_info with AMS error 12.
The separate long-lived root helper obtained the device component of
the AMS user agent and then hit the same error. Caller UID, a previous
framework cache in this process and arming the helper observer are
insufficient explanations. The two apps have different entitlements
and process contexts. This check cannot prove the result inside them.

The camera confirmed failure in Today, Music Home, GarageBand search
and the Apple Books detail request. Nine network 500 summaries in
those four captures had setup punctuation candidates. The opening
Music window included a literal match in a 500 AMS message from
itunescloudd with no corresponding 500 transport summary. It is
excluded from the nine. Public HTTPS returned 200 at 410 seconds
and at the end. StoreKit remained absent. These were signed-out trials.
Private run directories are `appstore-dec10/volatile-owners-20261212`
and `appstore-dec10/volatile-service-dirs-20261212`.
The second run also returned to TWRP, with the original ESP and seed
verified twice. Battery was 50 percent at that checkpoint.

The [paired reference reader](../../scripts/x910_catalog_reference.py)
reuses the existing USB OS trace workflow. It requires exactly one USB
reference, an existing pairing and a matching build. Use a separate
window per app and record visual results separately. It requests
non-sensitive events and retains only relative timings, fixed stages
and task outcomes. Restarted processes are excluded. It cannot supply
OSLog activity IDs or configuration URL matches. The local USB inventory
was empty. Host tests and the no-device path passed. No new reference
device result is claimed.

## Standard platform query for the media services (2026-12-12, 16:27 CET)

The November fp3 code still singled out fairplayd.A2, adid and
fairplaydeviceidentityd in the X910 system query for hypervisor presence.
That experiment predated the recovery of local daemon startup. It made
those three daemons see a different default from the apps. The new
source removes their exceptions. The existing display-only backboardd
special case, the device tree's platform setting and kernel callers
are unchanged. This test makes no claim that any particular daemon
queried the property during the failure.

The original arm64e object reproduced byte for byte. The baseline
relink reproduced after UUID normalization. Only hvg_sysctl.o changed
in the trial file list. The storage archive, three-job policy, menu,
helper, trust bundle, seed and all device-tree properties except the
fresh clock seed matched the previous trial. The XNU patch applied
cleanly at ac9718fb and reproduced the tested source apart from the
existing diagnostic observer. The prelink comparison, seal and loader
checks passed. The prelink report retains the known incomplete mappings.
The host regression compiles and exercises the platform-query code in
the patch. All 185 host tests passed.

On the SM-X910 with volatile Data, the clock was current before the
helper's time check. Public HTTPS first returned 200 at 402 seconds.
All eight runtime build checks matched. The three media daemons had
unchanged PIDs across both app launches. The original user-agent device
component was present while the independent initializer failed at
hardware_info with AMSErrorDomain 12. The two native configuration
profiles resolved Spain. StoreKit remained absent.

The camera confirmed “Cannot Connect” on Today and Music Home, with
the GarageBand search term and after the Apple Books detail request.
The five captures produced the same distribution of network 500
summaries as the preceding trial (2, 1, 2, 4, 1 respectively in the
table order below). Both runs independently yielded one literal setup
match in itunescloudd and nine punctuation candidates. The earliest
session and encoding failures again shared the first 500 activity
and immediate parent in each interval. During Music welcome the
daemon's first two failures followed the summary by 3.022 and 6.882 ms.
This replicates the setup association with the old exceptions removed.
The default platform result is sufficient for the observed liveness
and user-agent lookup. Catalog access is still unresolved.

The reboot took several minutes and the rescue listener did not
acknowledge. TWRP returned and the controller restored the starting
set. A separate read-only check verified all five files, the Data seed
and an unmounted ESP. The 43 percent battery was charging at about
+315 mA once the screen slept. The source change is local and the
installed kernel has not been replaced by this trial.

Local run directories are `appstore-dec10/catalog-default-platform-20261212`
and `appstore-dec10/root-24A446-full-20261212`. The latter contains the
[complete volume comparison and additional port references](compatibility-20261212.md#additional-working-device-reports-and-full-volume-check-12-december-1622-cet).

## Original session configuration matches the failing activity (2026-12-12)

**Correction to the earlier destination count.** The previous helper
treated closing punctuation on unquoted AMSURL fields as part of the
path. On this new physical run, the two spellings in the two applications
share a host and reduce to the same path when trailing punctuation is
removed. In itunescloudd that path also occurs literally. Counting the
spellings as independent destinations is unsupported. Earlier reports
lack the fields needed to reclassify their URLs.

The original AMSMediaTokenService and AMSMescal subprofiles independently
returned the same HTTPS host and path for `sign-sap-setup`. Their values
matched the literal spelling from itunescloudd. Both certificate-key
lookups returned values without comparable labels. The helper queried
only configuration. It never contacted the returned URLs itself. No
request data, credentials, response bodies, certificates or signatures
were collected. All comparisons use process-local ordinals. Keep each
report within one helper lifetime.

| Interval and process | Network 500 summaries | Match to setup in the same activity | First session failure after first 500 | First encoding failure after first 500 |
|---|---:|---|---:|---:|
| Today after Continue, AppStore | 2 | Punctuation candidate | 7.407 ms | 7.407 ms |
| Music welcome, itunescloudd | 1 | Literal and punctuation candidates | 3.354 ms | 6.919 ms |
| Home after Continue, Music | 2 | Punctuation candidate | 6.190 ms | 9.319 ms |
| GarageBand search, AppStore | 4 | Punctuation candidate | 7.564 ms | 12.929 ms |
| Apple Books detail request, AppStore | 1 | Punctuation candidate | 5.077 ms | 9.666 ms |

The first 500 in each interval shared the numbered activity and immediate
parent of the first observed session and encoding failures in that
process. The two Today labels first appeared at the same timestamp.
During the Music welcome, the first observed Music-process failure was
20.371 ms after the daemon's 500 summary. The two processes have
independent activity scopes. The camera confirmed “Cannot Connect” in
Today, Music Home, search and after the detail link. The detail link was
accepted but no product title or content was visible. All five captures
stayed below the 512-record cap. A 500 association is not a task-to-URL
binding. The reason for the server error remains unknown.

The helper's independent initializer again returned AMSErrorDomain 12
at hardware_info after the app launches. There was no corresponding
numeric hardware error in those app captures. Keep that experiment
separate from the session configuration finding. The helper is a
different caller. No conclusion that a particular SEP operation is
required for signed-out browsing follows from these results.

### Boot clock and controls

The retained diagnostic tree embeds 2026-11-20 17:45:11 UTC. Its bytes
reproduce from the local diagnostic template and that seed. The new
`--refresh-from` option in `scripts/x910_boot_utc_adt.py` requires this
reproduction against the unseeded `--adt` template before generating a
fresh copy. Only the eight-byte time field may differ. Prepare immediately
before staging and repeat the loader and hash checks. This is a per-boot
handoff. It does not implement a persistent RTC.

The original three-job kernel and menu were used with the new helper
and refreshed UTC. At 180 seconds the camera showed 12 December. The
helper found current time before any correction, within its 60-second
threshold. It did not call settimeofday. SpringBoard answered, the first
network sample at 345 s had local IPv4 alone, and the public bag returned
200 at 406 s. The service returned 200 again at the end. Correcting UTC
early did not remove the initial route delay. All eight build comparisons
matched. Both profiles resolved Spain. StoreKit remained absent.
Locationd was absent even though its on-disk override was absent in this
control, consistent with the first-boot experiment below.

The old helper build reproduced the previous add-on and trust bundle.
The new arm64e helper passed signature verification with unchanged
entitlements. Only the owned helper changed among 6,590 add-on entries.
The loader simulation and 184 host tests passed. The host suite still
reports file-handle warnings in older offline log readers. Private run
directory `appstore-dec10/catalog-profile-match-20261212`. Reproduce the
association comparison without the tablet or a network connection with
`python3 scripts/x910_catalog_setup.py /path/to/live-report.json`.

The temporary session declined personalized ads. No account or purchase
was used. The return was delayed and the independent rescue request
received no acknowledgement. ADB and OBS subsequently confirmed TWRP
3.7.1_12-0. The restoration and a second read-only preflight verified
the initial five ESP files, seed image and unmounted ESP. The flashed
diagnostic set therefore still has its original November time seed.
With the project's temporary TWRP charging setting reapplied and the
display asleep, three readings were +318, +316 and +317 mA at 43 percent.

The unresolved boundary is now the original session setup. A useful
positive control would be a signed-out stock 24A446 iPad performing
the same actions with time-ordered public diagnostics for setup and
visible content. The saved November iPad8,1 reports cover 22A3354 and
lack these fields. No protocol replay, replacement signer, identity
change or credentials are part of this comparison.

## First-boot locationd availability (2026-12-12, afternoon)

The add-on contains the helper's `enable-locationd` marker. On clean
Data, the kernel's lightweight policy disables the job before launchd
reads the list. The helper subsequently removes the key from the file,
with effect on the next boot. Each volatile boot starts from the seed
again. The earlier identity-service comparison had a missing override and
an absent process at the same time. The override file alone was misleading.

An isolated kernel removed only `com.apple.locationd` from the current
three-job policy's disabled list. The menu, device tree, helper add-on,
trust cache and seed matched the responsive clean comparison. The
original relink reproduced after UUID normalization. The arm64e build,
prelink comparison, seal and loader simulation passed. The kernel
retained the same known incomplete prelink mappings as the control.
This trial used App Store first and split its initial launch from the
Continue tap. Timing across boots is not a controlled performance test.

* On the SM-X910, SpringBoard answered, the three media jobs and
  locationd were running before and after the two app launches, and
  all eight stock file/cache checks matched. The first successful public
  HTTPS sample came 394 seconds after the host reboot request. Both
  profiles returned Spain. StoreKit remained empty.
* During the App Store welcome, jetpackassetd completed four network
  200 tasks and App Store completed two. The next interval recorded
  two 500 summaries and a canceled 401 in App Store. The earliest
  session and encoding errors followed the first 500 by 5.278 and
  9.242 ms, with a matching activity and immediate parent.
* At Music launch, itunescloudd logged a 500 in AMS with local failures
  but no corresponding CFNetwork 500 summary in that interval.
  In Music Home, the first session and encoding failures followed the
  first 500 summary by 6.198 and 9.529 ms. The two 401 tasks ended in
  cancellation. A later GarageBand search returned four 500 summaries
  and three canceled 401s. The camera showed “Cannot Connect” in all
  three views. Personalized ads were declined in volatile Data only.
* The standalone initializer failed at `hardware_info` with AMS error
  12. The versioned FairPlay, device identity, JetPack and StoreKit
  configuration endpoints all resolved from the helper. See the
  [platform comparison](compatibility-20261212.md#afternoon-checks-on-12-december-madrid) for live IOKit
  presence and the stock kernel comparison.

The original services were available earlier with the trial policy.
The catalogs remained unavailable. The trial stays isolated given past
CoreLocation stalls. The main reboot request had no immediate observed
return and the rescue listener did not acknowledge. TWRP subsequently
returned. The cause of the reboot is unconfirmed. The controller restored
and verified all five starting ESP digests and the unchanged Data seed.
Camera and ADB confirmed TWRP at 43 percent. Private run directory
`appstore-dec10/boot-policy-location-start-20261212`.

## Family service comparison and handoff (2026-12-12)

The original launchd declarations for itunescloudd and amsengagementd
include a family update notification. A temporary kernel removed only
com.apple.familycircled from the reduced startup policy. Compared with
the preceding responsive boot, only the staged kernel hash changed.
The loader simulation passed. The original family daemon was running
at both checkpoints. The eight 24A446 build checks matched, the two
AMS profiles returned Spain and the public controls returned 200.
StoreKit returned no storefront. Before dismissing the Music welcome
sheet, itunescloudd logged a 500 with local session and encoding
failures in the same activity. Music Home and App Store Today each
recorded a 500 and a canceled 401 and displayed “Cannot Connect”.
The test declined personalized ads only in RAM. The added service
did not resolve this failure and the trial kernel was not retained.
TWRP and the original seed were verified on return. A separate
read-only check confirmed all five original ESP hashes at handoff.

## Lock screen observation and an actual Music search (2026-12-12)

In the first keyboard trial, OBS showed a stale November 20 lock
screen even though the helper had confirmed the corrected calendar.
The helper remained reachable, with a Wi-Fi link but no global IPv4
route, no published interface IPv4 state and no public HTTPS result
after 18 samples. The test stopped before app launch. The observer
did not establish whether SpringBoard itself was hung.

The host now distinguishes an explicit SpringBoard response from a
completed helper command carrying a lock-status timeout. In the next
RAM-only boot, SpringBoard replied locked twice during startup. The
test then verified public HTTPS 200 and an unlocked screen before
launching Music. This tests the responsive path on hardware. Timeout
handling was tested on the host. All 178 host tests passed.

After confirming the Music search field and keyboard on camera, the
test entered bach using the on-screen keys and pressed Search. The
camera confirmed the Apple Music search scope and term, dismissed
keyboard, and “Cannot Connect”. Opening the search tab had one 500
and one canceled 401. The separate interval covering typing and
submission recorded six network 500s, five canceled 401s, one network
200 and one cached 200 in Music. These counts can include suggestions
and background work. They do not identify the main query response.
The Music opening trace again recorded a 500 in itunescloudd before
the welcome tap. Both native home tabs displayed the same connection
error. The final public HTTPS check returned 200. StoreKit remained
empty. Personalized ads were declined in the volatile session.
Both trials returned to TWRP with all five original ESP files and the
original Data seed verified.

## Search links and a repeat of Music startup (2026-12-12)

The original App Store showed the GarageBand search term and “Cannot
Connect” in the same picture. During the search interval, the AppStore
process logged eight network task summaries. One 200 and four 500s
completed at transport level. Three 401s ended in cancellation. No
results were visible. Accepting a Music link containing Bach left
Home selected and yielded no task records in the search interval.
The Music link therefore does not qualify as a submitted search.

In the preceding Music launch window, before the Continue tap,
itunescloudd had a network 500 and session and encoding errors.
Music itself had two completed network 200s and encoding errors
in the same window. The previous run's failure-free opening sample
was specific to that capture. The error can precede the welcome
tap. The native profiles again returned Spain, all eight stock
checks matched and StoreKit was absent. The tablet returned to
TWRP and the original ESP and seed digests were verified.

## Music launch versus Home, with the OneiOS marker (2026-12-12)

The [OneiOS device log summary](https://github.com/akshaynexus/OneiOS/blob/645671bc711e/docs/userland.md)
reports an explicit local-account storefront warning in itunescloudd.
The earlier X910 observer included the daemon in Music transport traces
but did not classify its storefront messages. The revised helper
distinguishes this specific warning from a generic missing storefront
and covers Music, musicd and itunescloudd. No account text is exported.

The X910 ran Music first. The launch capture ended before dismissing
the welcome sheet. The second started before the tap. The two samples
were separate and neither hit its limit.

| X910 app capture | Network 200 completed | 500 summaries | 401 with cancellation | Token encoding failure records |
| --- | ---: | ---: | ---: | ---: |
| Music opening | 4 | 0 | 0 | 0 |
| Music Home after Continue | 1 | 2 | 2 | 4 |
| App Store Today | 0 | 2 | 1 | 3 |

Music opening recorded four GUID warnings about missing bag input
and one prewarm marker. The observed encoding errors came later.
Neither Music sample included the specific local-account warning.
itunescloudd completed a separate network 200 in the Home sample.
The first 500 shared its activity with the first session failure in
both apps. The latter followed the summary by 6.487 ms in Music and
5.712 ms in App Store. These measurements do not identify the cause
of the 500. The camera confirmed “Cannot Connect” on both tabs.

Both profile regions remained Spanish and StoreKit had no storefront.
All eight stock checks matched a second time. Public HTTPS returned 200
before both launches and at the final check. The arm64e helper built,
the loader simulation passed and all 177 host tests passed. Personalized
ads were declined in RAM only. The original seed and five boot files
were verified after the X910 returned to TWRP.

## 24A446 build and WebKit control on X910 (2026-12-12)

The [port comparison](compatibility-20261212.md) identified a reported
build mismatch on Xiaomi. The Mac mounted the 24A446 OS and SystemCryptex
images read-only. The original OS `SystemVersion.plist` identified
24A446. Both installed app executables, both Info.plists, both
CodeResources manifests, the main arm64e dyld cache index and the
helper's mapped cache UUID matched the stock reference by SHA-256.
The cache UUID reference uses bytes 88 through 103 of the original
main cache header. The comparison covers eight checks. It does not
hash every subcache or inspect the apps' address spaces. The host
observer keeps only match states. The helper accepts no path input.

The original GPU driver displayed Apple's Spanish Music product page
in Safari. Safari and the WebKit GPU, WebContent and Networking
processes were present. This controls for basic web presentation only.
Today showed “Cannot Connect”. Music remained at its welcome sheet in
this run, with no acknowledged tap, so this run does not qualify Home.
The loader simulation and 176 host tests passed. Personalized ads were
declined in RAM. TWRP, the five original boot files and the original
seed digest were verified afterward.

## iTunes Store before any target launch (2026-12-12)

In a new RAM-only boot, a 12-second idle control reported no storefront
marker. The next capture launched only iTunes Store, before the helper
called the original AMS profile getters or StoreKit. The camera showed
album titles and artwork behind the notification prompt. MobileStore
completed 52 network and three cached HTTP 200 responses. During this
same capture, `itunesstored` emitted two missing-storefront markers.
The capture reached its recording limit, so later failures cannot be
excluded. The first subsequent StoreKit getter returned no storefront.
This proves the warning can occur before either target launches and
coexist with visible store content.

The helper now includes the original store daemon in storefront
observations during the other catalog traces. The host compares timing
for missing storefront and missing context independently per process.
The arm64e helper built, the loader simulation passed and 175 host tests
passed. The two AMS profiles returned Spain before and after the target
launches. The camera showed “Cannot Connect” in App Store Today and
Music Home. The apps again logged two 500 summaries each, followed
at some point in each capture by at least one canceled 401. Public
HTTPS returned 200 before each app and at the final check. Personalized
ads were declined in RAM. TWRP, all five original ESP files and the
original Data seed were verified after the test.

## Four native stores in a single volatile session (2026-12-12)

With the same X910 boot files as the destination comparison, the
public HTTPS checks returned 200 before each app. Counts refer to
CFNetwork task summaries in each foreground app. A completed 200
requires both a network 200 and successful transport completion.
None of these four samples reached the log limit.

| App | Completed network 200 | Network 500 | Network 401 with cancellation | Cache hits |
| --- | ---: | ---: | ---: | ---: |
| App Store | 1 | 2 | 1 | 0 |
| Music | 1 | 2 | 2 | 0 |
| Books | 3 | 1 | 1 | 0 |
| iTunes Store | 45 | 0 | 0 | 1 |

In the first three processes, the first 500 shared its activity with
the first local session and token encoding failures. Each of those
activities included both observed iTunes destination labels. The
single label seen in the preceding App Store run was not reproducible
as a unique match. Books also logged an AMS 401 in the Books service
family. Its welcome sheet obscured the center of the page and no
populated feed was verified. The older cached Books view is not a
positive control for a fresh request.

iTunes Store displayed album titles and artwork behind the notification
prompt. Its foreground trace contained no session or encoding failure.
StoreKit returned no storefront immediately before the comparison,
after Books, after iTunes Store and at the final check. An additional
earlier getter attempt was unavailable. Both AMS profiles returned
Spain before and after the apps.

App Store Today and Music Home both showed “Cannot Connect”. On
returning to Today, the error remained visible. Only `itunesstored`
had measured network tasks in that return window. Its two 500 summaries,
two missing-context events and two missing-storefront events cannot be
attributed to App Store. The time limit prevented a second Music view.
Personalized ads were declined in the volatile session. TWRP, all five
original boot files and the original Data seed were verified on return.

## Shared destination label in the first failing activity (2026-12-12)

The X910 diagnostic helper now attaches transient activity ordinals to
the existing sanitized AMS status reports. The host compares numbered
activities only within a process and HTTP status. Destination labels
represent a host and path within a boot. They exclude URL parameters.
No raw activity identifier, URL, header or account data is included in
the comparison.

| Network task | App Store Today, AMS destinations in that activity | Music Home, AMS destinations in that activity |
| --- | --- | --- |
| First 500 | 1 | 1 and 2 |
| Second 500 | 1 and 2 | 1 and 2 |

Both apps again shared the first 500 activity and its parent with
their own first session and encoding failures. The session failure
followed that summary by 6.330 ms in App Store and 5.465 ms in Music.
The encoding failure followed by 10.334 ms and 8.713 ms respectively.
Neither numbered destination matched the public bag's origins or
paths. The first activities share a destination label, but the
multiple matches in Music preclude assigning a unique destination
to its network task. The two apps continued to show “Cannot Connect”.
Both profile lookups returned Spain, StoreKit remained empty and
the independent public requests returned 200.

The arm64e helper built and passed signature verification. The local
packaging check reproduced the preceding add-on and trust bundle.
Only the owned helper changed among 6,590 add-on entries. The loader
simulation and 174 host tests passed. Personalized ads were declined
in the RAM-only test. Return to TWRP, all five original ESP files and
the Data seed digest were verified.

## First 500 shares the first session failure's activity (2026-12-12)

A second clean Data test used the same staged boot files. The host now
compares each timed task with the earliest recorded local failure of
each type in that process. Later failures cannot supply a match for the
first one. All 173 host tests passed, including out-of-order input,
reused task numbers across processes and ambiguous summaries.

| Relative to first network 500 summary | App Store Today | Music Home |
| --- | ---: | ---: |
| First session failure | +5.831 ms | +5.345 ms |
| First token encoding failure | +8.791 ms | +8.940 ms |
| First network 401 summary | +360.985 ms | +134.631 ms |

In **each** app the first network 500 task and the first two failure
markers shared a numbered OSLog activity and an immediate parent. The
second 500 and every observed 401 had different numbered activities and
parents from those two markers. Some 401 task messages lacked activity
information. The 500 association is stronger than the timing alone.
An activity can include several operations. This does not identify a
specific URL, explain the server response, or establish that a failed
hardware lookup caused it. No hardware status was recorded in either
app's capture. The iTunes service counts refer to two distinct host and
path combinations with no task-level attribution.

Both apps again showed “Cannot Connect”. Public HTTPS returned 200
before each app and afterward. Both profiles resolved Spain. StoreKit
remained empty. The trial declined personalized ads in RAM only.
TWRP, all five original ESP files and the original Data seed were
verified on return.

## First observed 500 precedes the session error on clean Data (2026-12-12)

The host observer compared native task events and local failures in
the same clock domain on the X910. The first network 500 summary
is the zero point below, independent for each app. No explicit response
timestamp was captured for these tasks. CFNetwork logged normal
transport completion for the 500s and cancellation for the 401s.

| First event relative to the first 500 summary | App Store Today | Music Home |
| --- | ---: | ---: |
| 500 task finished | +0.189 ms | +0.276 ms |
| Mescal session failure | +4.769 ms | +6.329 ms |
| Token encoding failure | +7.757 ms | +9.994 ms |
| 401 task resumed | +252.795 ms | +30.975 ms |
| 401 summary | +385.776 ms | +114.593 ms |

Both apps had a second 500. In App Store it occurred before the
first 401 summary. In Music it occurred between the two 401 summaries.
These are different tasks. The time sequence alone cannot identify
the underlying operation, establish causality or exclude an earlier
unrecorded local error. The previously measured standalone initializer
still provides independent evidence of a hardware information failure.

The camera confirmed “Cannot Connect” on both tabs. Public HTTPS
returned 200 before each app and at the final check. Both original
media profiles resolved Spain. StoreKit remained empty. Personalized
ads were declined in the volatile test session. TWRP, the five original
ESP files and the original Data seed were verified after the test.

## X910 network errors across captures and the TB710FU comparison (2026-12-12)

An offline review of 24 saved X910 reports selected only successful
log queries with an explicit same-task network 401 and cancellation
`-999`. The unit below is a process in a capture window. Multiple
windows can come from one boot, and a window can contain multiple
tasks. One Music window reached the capture limit.

| Process | Selected windows | Token encoding failure in that process | Also recorded a network 500 in that process |
| --- | ---: | ---: | ---: |
| AppStore | 32 | 32 | 31 |
| Music | 33 | 32 | 28 |

In the remaining Music window (`native-bootstrap-prerequisites`,
`music_launch`), only `itunescloudd` logged the encoding failure.
In all 31 timing records explicitly anchored to task resume, the first
observed token encoding failure in the same process preceded resume.
Activity and parent comparisons have yet to link the two operations.
The historical summaries lack the timestamps needed to order the
500s. The host observer now puts both HTTP statuses and the first
observed local failures on one relative clock across processes, keeping
response, summary and completion separate. A synthetic regression and
the other 171 host tests passed. This does not recover old timestamps.

The iPad8,1 reference on 22A3354 logged an absent Mescal signature
28 times in AppStore and 15 in Music. That marker alone is insufficient
to diagnose a failed catalog. The original filter used a specific
case-sensitive hardware error pattern. The later broader filter
received no AppStore or Music entries. Neither sample establishes a
successful hardware information call on the reference.

The [TB710FU hardware report](https://github.com/limingerf/UniXNU-tb710fu/blob/main/STATUS.md)
describes Mac App Store downloads after multiple changes on macOS.
The original iPad17 24A446 kernel cache has 308 fileset entries.
The X910 baseline and media-policy test kernels have 33 each.
Both include `FairPlayIOKit` with the original `IOKitPersonalities`,
`OSBundleLibraries` and all seven declared KPI entries in the prelink
metadata. The iPad cache provides the class `AppleCredentialManager`
through **AppleSEPCredentialManager**, a different bundle from the one
reported on the Lenovo. Its declared dependencies include AppleSEPManager
and IOSlaveProcessor. Neither is in either X910 fileset. This is not a
declared dependency of FairPlayIOKit. Static metadata cannot determine
runtime service availability or which service caused the failure.
No component from the macOS port was installed.

## Native profiles resolve Spain independently of StoreKit (2026-12-12)

In the X910's clean Data boot with the three media services active,
the original AppleMediaServices framework returned the Spanish
`storeFrontId` for both the AppStore and Music version 1 profiles.
The helper repeated all lookups after launching both apps. Pre-launch
and post-launch results were identical.

| Read-only lookup | Before | After |
| --- | --- | --- |
| AppStore profile, `storeFrontId` | Spain | Spain |
| Music profile, `storeFrontId` | Spain | Spain |
| AppStore profile, `currentStorefrontCountryCodeISO3A` | AMS 204 | AMS 204 |
| AppStore and Music profiles, `available-storefronts` | AMS 204 | AMS 204 |
| StoreKit storefront getter | Absent | Absent |
| Independent public bag header / top-level country | Spain / US | Spain / US |

This rules out a blanket absence of regional configuration in the
two tested profiles. It also shows that the ISO key probe alone cannot
determine if a profile has a region. The helper is a separate process,
so this does not establish which storefront the two apps actually send.
The independent public response contains `storeFrontId` inside
`urlBag` and the ISO field outside that dictionary.
[Apple's public configuration](https://bag.itunes.apple.com/bag.xml).

Public HTTPS returned 200 before each app and at the final check.
The camera confirmed “Cannot Connect” on both Today and Music Home.
The App Store trace had one canceled network 401 and the Music trace
had two. The arm64e helper built, the loader simulation passed and all
169 host tests passed. The tablet returned to TWRP with all five
original boot files and the original Data seed hash verified.

## Public country fields versus the native storefront (2026-12-12)

The public configuration returned a Spanish storefront in the response
header and a US country in the top-level `currentStorefrontCountryCodeISO3A`
field. The X910 observed this both before and after opening the native
apps. Independent Mac requests with Spanish and US English language
preferences produced the same combination. In the public response on
the Mac, the ISO country key is at the top level and absent from the
nested `urlBag` dictionary. The generic `bag-url` key used by the
older Music diagnostic was absent from that public response as well.
[Public configuration](https://bag.itunes.apple.com/bag.xml).

The helper's native AppleMediaServices AppStore profile returned
`AMSErrorDomain 204` for the ISO country key at both checkpoints.
StoreKit reported no storefront at both. The profile lookup and the
public GET are distinct operations. A missing key in a profile does
not demonstrate that Apple failed to send a country or that changing
the device locale would populate the storefront.

With the three media services active, the public HTTPS checks returned
200. On camera Today and Music Home both showed “Cannot Connect”.
The captures recorded one canceled network 401 in App Store and two
in Music. The arm64e helper built and all 169 host tests passed.
The X910 returned to TWRP with all five original ESP files and the
original Data seed image verified.

## Original hardware information call after restoring services (2026-12-12)

With the three media services active, the helper's original initializer
returned `AMSErrorDomain 12` at the hardware information stage both
before and after the signed-out app launches. This isolated check did
not request a signature. Neither sample supplied a more specific
numeric hardware status. The result shows why absence of `-42184` in
the app captures could not be taken as success of this separate check.

The public Apple controls returned 200 before the two launches and
afterward. The camera showed “Cannot Connect” on Today and Music Home.
There was one canceled network 401 in App Store and two in Music.
StoreKit reported no storefront. TWRP, the five original boot files
and the original Data seed were verified after the test.

## Identity service comparison (2026-12-12)

A temporary clean Data kernel started the original `identityservicesd`
alongside the three restored media jobs. The only job-list difference
from the revised media policy was removal of the identity service
from the disabled list. The service and the three media processes
were present both before and after the home-page tests. Public HTTPS
returned 200 before each app and at the final network check.

Today and Music Home both showed “Cannot Connect” after the first-launch
screens. The App Store product request also failed visibly. The artist
photograph was too dark to verify the view. Each of the four captures
recorded a network 401 paired with cancellation, and both apps still
logged session and media-token encoding failures. StoreKit returned
no storefront before or after the home-page tests. The identity service
experiment did not improve browsing, so the repository keeps only the
three-job correction. A regression test checks that the X910 source
storage policy keeps these three jobs available on a clean boot.
The host suite passed 169 tests. The tablet returned to TWRP, where
the five original ESP files and the original Data seed were verified.

The new OneiOS 0.1.81 release covers the build, telemetry and display
work. The latest ASoftware Samsung report records a successful iOS 27
run on the SM-S948B. Neither reports signed-out browsing by both native
apps or identifies a new fix for the X910's failing session.
[OneiOS 0.1.81 release](https://github.com/akshaynexus/OneiOS/releases/tag/v0.1.81),
[Samsung SM-S948B report](https://github.com/alpersamur3/asoft-ios-android/issues/928).

## Post-welcome catalog comparison on clean Data (2026-12-11)

The X910 reported volatile Data, the original staged-app mount, a
current clock and a working public route. Apple's bag returned HTTP
200 before opening App Store and the public artist page returned 200
before Music. The test dismissed both first-launch screens and chose
to turn off personalised ads in this temporary session. The camera
showed “Cannot Connect” on both Today and Music Home. StoreKit had no
storefront before or after. Each app had one network 401 paired with
cancellation. Both processes recorded a hardware-information failure
with status `-42184`.

The fresh boot had disabled launchd entries for `amsengagementd`,
`adid` and `fairplayd.A2`. None of the three were running at either
checkpoint. The saved Data baseline previously showed all three active.
The source storage build uses `storage/BootWatchdogPolicy.c` for this
boot policy. Its object reproduced byte for byte, and the original
link reproduced after normalization. A temporary comparison build
omitting just these three entries from the lightweight job list passed
the loader simulation. The native app and validation binaries were
unchanged.

The comparison kernel booted on the X910. Before opening the apps
and after both attempts, all three original processes were running
with no matching disabled override. Both stores accepted the launches.
The anonymous HTTPS controls returned 200 before each app and at the
end. StoreKit still reported no storefront at both checkpoints.

| Clean Data result | Original lightweight policy | Revised media policy |
| --- | --- | --- |
| Running media jobs from the three examined | 0 | 3 |
| App Store Today | Cannot Connect | Cannot Connect |
| Music Home | Cannot Connect | Cannot Connect |
| App Store network 401 paired with cancellation | 1 | 1 |
| Music network 401 paired with cancellation | 1 | 2 |
| Hardware information status in the two apps | -42184 | No numeric status captured |
| AppleMediaServices error 12 in the two captures | Observed | Not observed |
| AppleMediaServices error 11 in the two captures | Not observed | Observed |

With the revised policy, both processes reported Mescal session and
media-token encoding failures. The missing numeric hardware error does
not confirm that the original hardware query succeeded. This corrects
an unintended service disablement at first boot. The catalogs still
failed with the same fresh seed, clock correction and original apps.
All 168 host tests passed. Both runs returned to TWRP with all five
original boot files and the original seed verified. The change is in
the X910 source, and the device kept its previous boot configuration.

## Delayed public route on clean Data (2026-12-11)

In the clock-corrected volatile boot, the helper was reachable over
the LAN while Network.framework had no usable IPv4, IPv6 or DNS path.
The system configuration snapshot showed an active `en0` and local
IPv4, but no global IPv4 router, DNS servers, or published `en0`
service. A direct public TCP control failed with `ENETUNREACH`.
IPConfiguration accepted one refresh of the existing lease. The
immediate post-refresh sample still had no usable public route.

The apps opened and passed their welcome screens before a successful
public HTTPS control. The route was published later in the same boot,
name resolution and IPv4 TCP succeeded, and the public bag returned
HTTP 200. This does not establish that the earlier refresh caused the
recovery. StoreKit still reported no storefront at the final probe.

A repeat waited for the public route before opening either app. The
service, default router and DNS appeared together between the host's
393-second and 402-second checkpoints without a lease refresh in that
run. A public Apple HTTPS control returned HTTP 200 immediately before
each app opened and again at the end. Music's signed-out Home screen
showed “Cannot Connect”. Two native Music tasks received network 401
and ended with cancellation. Music also logged hardware-information
and token-encoding failures. After the first welcome was dismissed,
the native App Store showed the Personalised Ads choice. The capture
did not pass that choice, so it did not qualify the App Store catalog.
StoreKit reported no storefront both before and after the app attempts.
Both runs returned to TWRP with all five original ESP files and the
original Data seed hash verified.

## Clean Data with a current clock (2026-12-11)

In the verified RAM-only boot with the original staged-app mount,
the helper used iPadOS's native time setter to correct the clock to
the Mac's current UTC. The command is scoped to the volatile boot.
The system returned success, and the next sample confirmed the clock
was current. The public Music site responded HTTP 200 and Apple's
public bag responded 200 at the end of the run.

Both original apps opened through FrontBoard and displayed their
first-launch welcome screens. No account was entered. The welcome
screens prevented this run from verifying either catalog. StoreKit
reported no storefront before and after the launches. The helper
built for arm64e and all 168 host tests passed. The first clock test
returned to TWRP with all five original ESP files and the original
Data seed hash verified.
[Apple's date and time guidance](https://support.apple.com/en-ie/108093).

A repeat verified the runtime RAM-only flags again, corrected the clock,
and opened the two apps without signing in. The Continue buttons
dismissed both welcome screens. The camera then showed “No Internet
Connection” in each native app. Music logged `NSURLErrorDomain -1009`
and two observed network tasks ended with an error before a counted
HTTP response. There was no confirmed public bag HTTP response in this
second boot, and StoreKit still reported no storefront. The first boot's
HTTP 200 and this boot's post-welcome app results were separate tests.
They do not yet qualify a clean boot with verified public HTTPS and
both catalogs visible together. The repeat also returned to TWRP with
all five original boot files and the original Data seed hash verified.

## Stock staged-app mount on clean Data (2026-12-11)

The saved Data baseline registers App Store and Music. The first
successful RAM-only boot with `x910-apps=4` instead offered to restore
App Store. In mode 4 the port copies staged apps to its own directory
on Data and mounts that directory over `/Applications`. A second
RAM-only test set `x910-apps=0` to use the port's preexisting read-only
mount of the original staged directory. The kernel and seed were
unchanged. The loader simulation and all 168 host tests passed.

On the X910, `kern.bootargs` confirmed volatile Data, no disk logger,
and mode 4 inactive. Both original bundle descriptors existed under
`/Applications` and were absent from the mode-4 copy directory.
LaunchServices reported both App Store and Music as installed system
apps with canonical paths and matching filesystem nodes. This
establishes registration in the alternative boot. The screen still
showed the Apple logo during early FrontBoard attempts and neither
attempt reported a successful launch. The standalone sample showed a
Wi-Fi route, but the clock was stale, the public bag was unverified,
and StoreKit still reported no storefront. Catalog loading remains
unqualified in this boot. The guarded rollback verified TWRP, all
five original ESP files and the original seed image.

OneiOS documents a recovery boot that re-registered the stock App
Store, Safari and Camera after a 27.2.1 upgrade on a Galaxy S24 Ultra.
That result covers app registration. It does not show whether the
native catalogs loaded or whether the same technique works with a
fresh X910 Data seed.
[OneiOS recovery notes](https://github.com/akshaynexus/OneiOS/blob/main/docs/building.md).

## Boot overrides and an isolated Data control (2026-12-11)

The saved launchd override still marks `identityservicesd` disabled,
and the process was absent before and after the signed-out tests. The
preferences, activation, location, context, background network and
media engagement processes were running at both times and had no
matching disabled override. Both preferences jobs use `cfprefsd`, so
the process-name checks do not distinguish their instances. The helper
confirmed the existing allowed media engagement endpoint. The other
endpoint names are outside its lookup allowlist, so they have no
registration measurement. No stored override was changed.

StoreKit reported no storefront at both checkpoints. App Store and
Music had canceled network 401 tasks and the public Music page and
Apple bag returned HTTP 200. This provides no causal link between the
stored identity-service override and either catalog failure. The
camera recorded connection errors in both native apps. The five
original ESP files were verified after the tablet returned to TWRP.

A local comparison candidate changes the owned boot menu's default
entry from `sheng-data-persist=2` to `sheng-data-persist=0`, using the
same verified Data seed. The X910 driver uses RAM for seed writes and
does not open the persistent Data window in mode 0. Kernel seal
qualification produced identical kernel bytes and the loader simulation
passed with the 1022-byte argument string. This is host qualification
only. In the first hardware boot, the helper was unreachable and the
original ESP files and seed were verified after TWRP returned. A second
boot with camera checkpoints showed why: `SourceStorage` stopped boot
because `sheng-log=1` requires the UFS log window, which refuses to open
in mode 0. No native app was tested in either boot. The corrected test
entry disables this diagnostic writer with `sheng-log=0`; it passed the
loader simulation and the kernel bytes stayed identical. On hardware
the corrected entry reached the iPadOS lock screen at the three-minute
checkpoint, past the previous panic. The lock-screen date was stale
and the authenticated remote helper was not reachable at its usual LAN
address during the visual capture window. This window does not qualify
public HTTPS, StoreKit or either catalog in the RAM-only boot.

A later connection in the same boot reached the authenticated helper
with a valid clock and HTTP 200 from Apple's public bag. StoreKit still
returned no storefront. Both FrontBoard launch requests returned no
success. The camera showed the system's “Restore App Store?” prompt,
which says the app was deleted and needs to be restored. The same prompt
was still visible during the Music attempt, so Music's own UI and
installation state were not verified. The boot-argument property query
did not return the persistence flags. The guarded menu readback and the
fresh English UI support the RAM-only interpretation, with no independent
runtime boot-argument confirmation. No restore was requested from the
dialogue in this capture. The guarded rollback verified TWRP, all five
original ESP files and the original seed image after the test.

## Runtime extension registry (2026-12-11)

LaunchServices returned one exact bundle identifier match for each of
the six queried extensions before and after the signed-out native app
tests. These were the App Store event service and widgets, the Apple
Media Services follow-up extension, Music widgets and StoreFlow, and
the Settings import extension as a control. The helper used its
existing context and performed lookup only. Registration establishes
visibility in that context. It does not establish that the stores
invoke a given extension, or that its work succeeds.

The original Music `StoreFlowExtension.appex` declares the
`com.apple.storekit.cloud-service-setup` extension point. This matches
the StoreKit setup flow for services such as Apple Music subscription.
It is not evidence that the extension supplies the signed-out feed.
[Apple's description of cloud service setup](https://developer.apple.com/documentation/storekit/skcloudservicesetupviewcontroller).

In the same boot, the camera showed a connection error in the original
App Store and the Music album view. The App Store capture paired a
network 401 with `-999`. The Music album capture did not contain that
pair. The public Music site and Apple bag returned HTTP 200. StoreKit
reported no storefront before or after. The arm64e helper built and
all 168 host tests passed. The five original ESP files were verified
after the tablet returned to TWRP.

## Stock configuration resources on the running X910 (2026-12-11)

A read-only comparison used both original 24A446 disk images, mounted
read-only, and the paths resolved by the running X910. All 32 selected
bundle descriptors or signature resource manifests matched by SHA-256.
The set covered StoreKit, StoreServices, AppleMediaServices, AppStoreDaemon,
JetCore, the relevant Accounts plug-ins and App Store and Music bundle
extensions, including `StoreFlowExtension.appex`. The baseline add-on
inventory had no direct matching path for any of the 32. The bundle
descriptors establish that the resources exist at the runtime paths.
They do not establish plug-in activation or account database state.

StoreKit reported no storefront before and after the app captures.
The camera confirmed connection errors in the native App Store and
the Bach album view. Each of those captures had a network HTTP 401
task ending in cancellation. Apple's public bag and the public Music
page returned 200. This eliminates missing or altered files in the
verified set as the cause. The round reused the diagnostic helper.
The tablet returned to TWRP and all five original ESP files were verified.

The latest public ASoftware Android update added reports for OnePlus
and Samsung phones. Their reported results cover device bring-up and
do not establish working native storefronts from the original media
services on those phones. The linked Switch project had no new public
source revision or release for its December 11 storefront demo.
[ASoftware device update](https://github.com/alpersamur3/asoft-ios-android/commit/3047187c155ca2461da03457374736af8cc3f2c0),
[Switch source history](https://github.com/brunostjohn/ios-on-switch-lmao/commits/main/).

## Immediate OSLog parent comparison (2026-12-11)

A five-message control on the X910 identified the synthetic child and
its expected parent and distinguished two independent activities.
The probe uses only the activity and immediate parent fields. Neither
the native activity identifiers nor their mapped ordinals are exported
in the report. The arm64e helper built and all 168 host tests passed.

Four capture windows had a canceled network HTTP 401 task: Music
launch, the Bach artist request, App Store launch, and the Apple Books
listing in App Store. Each had observed parent IDs on both the 401
task and the local session and media-token encoding failures. None
of those IDs matched an immediate parent or a direct parent-child
relationship across the two sets of events. Some task records had no
activity. The result excludes those specific links in the observed
records. A higher ancestor, an asynchronous handoff or a shared
dependency could still relate the failures. The Music album capture
contained no matched 401.

The camera showed the App Store connection error and the Music album
connection error. The artist photo was too dark to verify the view.
The public Apple bag and the public Music site returned HTTP 200.
The standalone App Store listing was not requested in this run after
the previous boot returned 429. StoreKit returned no storefront
before and after the app captures. TWRP and all five original ESP files
were verified after the test. The Switch's published demo still
does not validate native signed-out browsing.
[Switch Apple Music demonstration](https://x.com/brunostjohn/status/2131394865762058719),
[Switch App Store demonstration](https://x.com/brunostjohn/status/2131181738915135845).

## Unified log activity comparison (2026-12-11)

A control running in the helper on the X910 identified all four test
messages. The two messages in the first activity shared a group, the
second activity had a different group, and the outside message had no
activity. The helper uses ephemeral ordinals for the known packed
24A446 entry layout. The report retains only group counts and overlap
results. The arm64e helper built and all 168 host tests passed.

The following captures each contained one network HTTP 401 task that
ended with `-999`. In all three, the numbered activity group from the
task's transport logs differed from the observed groups for both the
local session failure and the media-token encoding failure.

| Capture | Timed local session failure before the task resumed |
| --- | ---: |
| Music foreground launch | Unavailable |
| Bach artist link | 37.0 ms |
| App Store foreground launch | 280.0 ms |

Some task messages had no activity. The comparison covers the
activity IDs available in the captured records. It does not record
activity ancestry or exclude a causal dependency between activities.
The Music album and App Store detail captures did not contain a
matched 401. The camera images were dark in this round and did not
qualify any native view. StoreKit still reported no storefront before
and after. The Apple public bag and Music website returned HTTP 200.
The standalone App Store listing returned 429, separately from the
native App Store 401. Prior X910 runs obtained 200 from that web page
while the native App Store returned 401. The X910 returned to TWRP
and all five original ESP files were verified after the test.
[OSLog activity identifier](https://developer.apple.com/documentation/oslog/oslogentryfromprocess/activityidentifier).

## Music timing repeat with a foreground launch (2026-12-11)

Music opened through FrontBoard before requesting the Bach artist
and album links. Each detail trace observed a network HTTP 401 summary
and `-999` on the same task. Neither contained the explicit response
timestamp, so these deltas use the start of the corresponding task.
The App Store product request repeated the same ordering as a control.

| Native detail request | First local session failure before the task resumed | First media-token encoding failure before the task resumed | Cancellation after the task resumed |
| --- | ---: | ---: | ---: |
| Music artist | 25.9 ms | 22.4 ms | 198.7 ms |
| Music album | 52.9 ms | 44.9 ms | 216.7 ms |
| App Store Apple Books | 58.5 ms | 55.0 ms | 50.7 ms |

The camera confirmed a connection error on the Music album view
and the App Store detail view. The Music artist image was too dark
to verify its visible state. Apple public HTTPS returned 200.
StoreKit reported no storefront at the beginning or end. The local
failures and the network activity are observed in the same process
and capture window. The measurement does not prove they belong to the
same operation or identify why the local session fails. TWRP and all
five original ESP files were verified after the test.

A read-only macOS control used the public OSLog activity identifier
on four synthetic messages. A synchronous record and a record sent
via a dispatch queue shared a logged activity. A separate activity
was distinguishable and the outside message had no activity. An
own-process URLSession request to a loopback server obtained HTTP 401
and the app's completion log shared the request's activity. This
qualifies grouping for the host's own logs only. No grouping of
native CFNetwork and media failures has been measured on the X910.
[OSLog activity identifier](https://developer.apple.com/documentation/oslog/oslogentryfromprocess/activityidentifier).

## Native media error timing (2026-12-11)

The diagnostic helper timestamps allowlisted AppleMediaServices and
CFNetwork records with the original OSLog event time. The host report
keeps only deltas for a task with a network HTTP 401 summary. It uses
the response time when observed. The host parser can label the task
resume as its time reference if the response timestamp was not logged.
The first local failure within a capture is measured by process, so
its proximity to a response does not imply a shared request. The
arm64e helper built and all 167 host tests passed.

In the first hardware pass, the direct links were accepted but the
camera did not resolve either detail view. Neither capture contained
the previously observed 401 or local media-token failure. The original
iTunes Store then showed offers and euro prices behind its welcome
sheet, with four completed network HTTP 200 responses and 41 HTTP 200
cache summaries. StoreKit still reported no storefront at the start
and end. All five original ESP files were verified after TWRP returned.

After launching each app through FrontBoard and requesting the two
detail links, the camera showed “No se puede conectar” in both native
apps. StoreKit had no storefront before or after and both public HTTPS
controls returned 200. The App Store launch and detail traces each
contained one complete network 401 observation with a `-999` result.

| App Store capture | First local session failure before the task resumed | First media-token encoding failure before the task resumed | Cancellation after HTTP 401 response |
| --- | ---: | ---: | ---: |
| Native launch | 65.3 ms | 62.2 ms | 45.5 ms |
| Apple Books detail | 61.2 ms | 57.5 ms | 4.6 ms |

Music logged local session and media-token failures both at launch
and at the artist link. Only the artist capture had a network 401
summary attached to `-999`. It lacked the explicit response event
that the initial timing report required, so that report cannot
establish Music's order. The artist photo was too dark to verify the
detail view. The fallback that anchors to task resume is covered by a
host regression test. The App Store measurements showed an earlier
local failure and a later canceled request. They did not identify a
shared request context or why the local session failed. TWRP and all
five original ESP files were verified after the second boot.

The recent OneiOS issue titled “Apple Music version for App Store”
discusses an Android APK dependency. It contains no result for the
native iPadOS Music catalog. No post-demonstration Switch source change
was published on main at the time of this check.
[OneiOS discussion](https://github.com/akshaynexus/OneiOS/issues/188),
[Switch main history](https://github.com/brunostjohn/ios-on-switch-lmao/commits/main/).

## Switch OLED hardware demonstrations (2026-12-11)

Bruno St John's December 11 posts show the App Store purchase history
with an app downloading and other apps marked Open, the iCloud pane
with a signed-in account, and the original Music interface showing an
album alongside an Apple Music individual subscription confirmation.
The author reported that obtaining a new free app did not yet work.
The posts do not establish signed-out browsing, sustained track playback,
the result of the original hardware-information call, or the build used.
[App Store downloads](https://x.com/brunostjohn/status/2131181738915135845),
[iCloud](https://x.com/brunostjohn/status/2131173862071030087),
[Apple Music](https://x.com/brunostjohn/status/2131394865762058719).

The public Switch source includes a December 6 change that adds a
separate signing and account provisioning stack and integrates it with
compatibility code loaded into system processes. A follow-up changes the
activation compatibility layer. The project's feature matrix on public
main still lists these services as out of scope. The photos are newer
than that revision and do not tie the results to an exact source tree.
The Switch source files inspected for the newer iPadOS 27 configuration
target 24B119. The X910 test configuration is 24A446.
[Switch service change](https://github.com/brunostjohn/ios-on-switch-lmao/commit/620b8b9a64efdc92ea81bba05c9d3e5d0878d08a),
[activation follow-up](https://github.com/brunostjohn/ios-on-switch-lmao/commit/ba6961ad4d746bb55d3a08b2160afa0d91bd91b9),
[published feature matrix](https://github.com/brunostjohn/ios-on-switch-lmao/blob/ba7e0fb06767/docs/what-works.mdx).

The author's December 2 post explicitly describes using a FairPlay
component from Apple's Android app under Darwin. It predates the
December 11 demonstrations. This supports the alternative-path reading
of the public source and gives no result for the stock iPadOS device
information query.
[Author's December 2 post](https://x.com/brunostjohn/status/2127921879180566546).

Two nearby commits address different symptoms. The board identifier
change targets the macOS USB software update lookup. The `chronod`
change avoids a display startup timeout while the Tegra driver warms
GPU state. Neither change reports repairing the media storefront or the
original device-information query. The corresponding X910 observations
remain a valid clock and working public HTTPS alongside a missing
StoreKit storefront and the native hardware-information error. No
Switch service implementation or firmware change was applied to the X910.
[USB update lookup](https://github.com/brunostjohn/ios-on-switch-lmao/commit/dad8f326a3243c5014da39afddc059bf81590fff),
[display startup](https://github.com/brunostjohn/ios-on-switch-lmao/commit/ddd851a478fc4dd974f49ec5c84a7263178ce4e9).

## System proxy and anonymous HTTPS control (2026-12-11)

The X910's normal CFNetwork system proxy selection reported a direct
route for the public iTunes bag, the Apple Books listing on
`apps.apple.com` and the Bach artist page on `music.apple.com`.
This was checked before and after the native apps opened, without
evaluating proxy scripts or changing network configuration.
All three anonymous requests returned HTTP 200 on the same boot.

The original App Store and Music detail captures still paired network
401 responses with cancellation `-999`. The App Store image shows
the connection error. The Music image is too dark to verify the view;
its task failure was measured from the process log. StoreKit still
returned no storefront. The result excludes a configured primary
system proxy for the three checked public URLs. It does not identify
the destination or effective route of the native 401 requests.
The arm64e helper built and all 166 host tests passed. The X910
returned to TWRP with all five original ESP files verified.
[Apple's network requirements](https://support.apple.com/es-es/101555).

## Original launch configuration and StoreKit product control (2026-12-11)

The launchd cache inside the verified X910 ESP add-on was compared
against the original 24A446 OS image mounted read-only. All 18
matching service definitions were identical, including AppSSO,
AuthBrokerAgent, StoreKit, JetPack, Accounts, AppleMediaServices,
FairPlay and the iTunes daemons. The only modified original jobs
were backboardd and iconservicesagent. The two added jobs were the
X910 helper and Wi-Fi supplicant. The archived add-on contained no
replacement entry named for the media storefront frameworks. This
comparison covers the bundled launchd declarations. The device's
live disabled-job state was checked separately in the endpoint round.

The public `SKStoreProductViewController` API could be called for
the Apple Books listing from isolated root and mobile helper
processes. Both callbacks reported a StoreKit-domain error. No view
was presented and no purchase was requested. This control does not
reproduce the application scene and code-signing context of a regular
iPad app. The original App Store and Music detail views still failed
on the same boot, with their paired HTTP 401 and cancellation observed
again. The public bag returned HTTP 200 and StoreKit had no storefront
before and after. The X910 returned to TWRP with all five original
ESP files verified.
[Apple's StoreKit product view controller reference](https://developer.apple.com/documentation/storekit/skstoreproductviewcontroller).

The repeat recorded the numeric error in both process contexts:
`SKErrorDomain 0` (`SKErrorUnknown`). The API did not classify
the failure as a specific storefront or permission error. The
callback's error is distinct from the 401 observed in the native
app's separate capture. Both native apps repeated the 401 and
`-999`; the App Store photograph still shows the connection error.
The repeat's Music photograph is too dark to verify its visible
state. The prior Music photographs and repeat transport logs are
separate evidence. The arm64e helper built and all 166 host tests
passed. The X910 returned to TWRP with all five original ESP files
verified after the repeat.
[StoreKit's unknown error code](https://developer.apple.com/documentation/storekit/skerror/code/unknown).

The OneiOS v0.1.79 and v0.1.80 records include a change in its hosted
FairPlay relay after a policy denial on a physical S24 Ultra. The
published validation of that change is on the build host. The
release materials do not confirm working native storefronts on the
phone. X910 has prior direct observations of the original FairPlay
user client opening successfully and returning across the IOKit
boundary. Its current hardware-information error occurs after the
native Mach round trip. The comparison does not reproduce OneiOS's
relay-registration failure on X910.
[OneiOS relay report and validation](https://github.com/akshaynexus/OneiOS/pull/241),
[OneiOS v0.1.80](https://github.com/akshaynexus/OneiOS/releases/tag/v0.1.80),
[X910 IOKit observations](../../docs/notes/x910-fairplay-iokit-observed-20261113.md).

An offline search of the two earlier public-field X910 log archives
found formatted IOKit policy denial messages but none naming the
FairPlay or catalog processes in the filtered records. The archives
have decoding and time coverage limits. This enriches the comparison
with OneiOS without implying that every call passed policy.

## Explicit native catalog navigation (2026-12-11)

The camera confirmed distinct selections of Apps, Games and Search
in the original App Store. Apps and Games displayed “No se puede
conectar”. Search displayed its empty landing page and search field.
No query was submitted. Each of those views logged one network 401
that CFNetwork paired with cancellation `-999`. Search also logged
three completed network 200 responses. The capture did not associate
those responses with any visible catalog items.

The original Music app opened on the explicitly verified Home tab.
Radio was selected separately and showed “No se puede conectar”
before any station was selected. Opening the public Goldberg
Variations album link produced “Se ha producido un error” and no
track list. Radio and the album view each logged a network 401
paired with `-999`. This was a browsing check; Apple documents
an account requirement for playing its live Apple Music stations.
StoreKit was absent before and after the round, with HTTP 200 on
the public bag each time. The X910 returned to TWRP with all five
original ESP files verified.
[Apple's Music radio guide](https://support.apple.com/guide/ipad/listen-to-radio-ipad32875046/ipados).

A second hardware round used the existing bootstrap lookup to check
the four original endpoints declared for AppSSO, AuthBrokerAgent,
JetPack assets and StoreKit configuration. All four resolved before
opening the apps and again after both public detail links failed.
AuthBrokerAgent was not running at either process snapshot and had
no matching disabled-job entry. The lookup sent no messages to
the target services. These results rule out missing registration
from the helper's bootstrap context. They do not prove that either
app used all of the endpoints or that the endpoints answered a request.
Both native detail views again recorded a 401 and `-999`. The arm64e
helper built, all 166 host tests passed, and the five original ESP
files were verified after the X910 returned to TWRP.

## Native iTunes Store control on the X910 (2026-12-11)

The original iTunes Store app (`MobileStore`) opened signed out and
showed Spanish music releases, cover art and euro prices behind its
first-launch sheets. The capture correlated 49 network HTTP 200
summaries with successful completion in MobileStore itself. No 401,
cache hit or error completion was recorded in that process during
the capture. The sheets prevented visual verification of the
requested album detail. No purchase or sign-in was attempted.
The same native storefront sample recorded two `AMSErrorDomain 204`
mentions while content was visible. The sample does not identify which
keys produced those errors.
[Apple's iTunes Store browsing and purchase flow](https://support.apple.com/es-es/109338).

App Store Today and Apple Music remained empty later in the same boot.
The short capture after opening iTunes Store did not contain a paired
401 in either app. It did contain a Music cancellation and the earlier
AMS and media token failures. StoreKit had no storefront at the
beginning and end. The iTunes Store result verifies that a different
original Apple storefront can receive and display content on this
X910. It does not show which individual response supplied the artwork
or why App Store and Music failed.

A separate local HTTP control sent a 200, a plain 401 and a 401 with
a Basic challenge to the tablet's ordinary helper session. The helper
received all three status codes without returning a URL cancellation.
This only covers that session and the local HTTP server. Return
to TWRP and the five original ESP hashes were verified.

When the three native apps opened sequentially in a repeat boot,
StoreKit was absent immediately after iTunes Store showed its feed.
Waiting approximately two minutes with App Store in the foreground
did not load Today. Music also showed “No se puede conectar” at the
late check. The photographs show that Music restored Search on launch.
The `music_home` label in these runners identifies that launch
window. It does not by itself establish the selected tab.

The original StoreServices `SSDevice.storeFrontIdentifier` getter
also returned no value from fresh root and mobile helper processes.
It stayed absent before opening the apps, while iTunes Store showed
content, and after testing App Store and Music. StoreKit stayed absent
at the same checkpoints. The helper called the getter and reported
availability without recording a storefront identifier.

The camera confirmed Music restored Search first. After selecting
Home explicitly, the sidebar and page title both showed “Inicio”
and the content area displayed “No se puede conectar”. The network
capture covers the launch and the tab transition. Its 401 and
cancellation cannot be assigned to Home alone. App Store Today was
still empty in the same boot. Both follow-up rounds returned to TWRP
with all five original ESP files verified. The arm64e helper built
and 166 host tests passed.

ASoftware's newer Android release includes a Galaxy S23 Ultra port
with the X910's SM8550 family. The S23 Ultra's own device record
describes the initial boot and Wi-Fi, without a specific store or
Music catalog result. Its Android README reports signed-out browsing
for the hosted iPhone stack and the release still lists App Store
sign-in and downloads as unavailable. The related new Motorola report
records a successful boot, with the catalogs unverified.
[ASoftware Android release](https://github.com/alpersamur3/asoft-ios-android/releases/tag/v0.1.9.1),
[Galaxy S23 Ultra device record](https://github.com/alpersamur3/asoft-ios-android/blob/aeaf792e/ports/device/samsung/dm3q/port.toml),
[Motorola boot report](https://hackios.appaiproxy.com/device/motorola-razr-plus-2023).

## HTTP 401 and the native task cancellation (2026-12-11)

The original 24A446 CFNetwork log includes the numeric completion code
on its task error line. The helper now pairs that number with the
HTTP status for the same task inside each capture window.

| Native X910 view | HTTP 401 network tasks ending in `-999` |
|---|---:|
| App Store Today | 1 |
| Apple Books listing in App Store | 1 |
| Music foreground launch (Search in the photograph) | 1 |
| Bach artist page | 1 |

This confirms the 401 and cancellation belong to the same task in all
four cases. CFNetwork did not emit a classified AppSSO action in the
initial capture. The packaged launchd configuration declares both
`AppSSODaemon` and `AuthBrokerAgent`. The AppSSO daemon, `accountsd`
and `akd` were running before opening the apps, after App Store Today
and after Music foreground launch. `AuthBrokerAgent` was not observed in the process
snapshots. This is a liveness measurement, not an XPC availability test.

With debug-level public logging enabled for CFNetwork and Network,
the App Store Today and Apple Books listing and the Music Bach page
again paired a network 401 with task cancellation. The Music foreground
sample did not include that task. None of the four captures exposed
a classified request URL or authentication-challenge message.
The helper skips the request and response header and body templates
and publishes only the fixed diagnostic labels.

A connection-ID correlation trial also reproduced the paired 401 and
`-999` in all four views. The standalone public bag control returned
HTTP 200 but emitted no classified connection/task pair. The app captures
likewise did not link the 401 to a connection with an identified host.
This method was not qualified for host attribution on the X910.
StoreKit still returned no storefront. Both original apps remained
without catalog content in the camera samples.
All three rounds returned to TWRP with the five original ESP files
verified. Recovery after the first round used the independently
verified X910 USB target because another Android device was present.
The host suite passed 166 tests and the arm64e helper built successfully.

## Related UniXNU macOS work and public app controls (2026-12-10)

The Xiaomi Pad 6S Pro shares the X910's SM8550. A UniXNU pull request
reports Apple Music playback on that tablet under macOS 27.3 with a
replacement playback path. The earlier prototype was the one tested
on hardware. This is evidence for macOS playback on that SoC.
The report does not qualify signed-out browsing or the original
iPadOS App Store and Music request flow.
[UniXNU macOS Music report](https://github.com/UniXNU/UniXNU/pull/334).
The earlier sheng-macos-link-lab port opened the macOS App Store on the
same Xiaomi model. Its archived hardware report has no working Wi-Fi
stack, so the launch is not a verified catalog fetch.
[Archived sheng macOS hardware report](https://github.com/mataht/sheng-macos-link-lab#english-summary).

The newer UniXNU MinimalAppleACM catalog entry documents a macOS
LocalAuthentication dialogue repair. Its on-device test exercises
local administrator password verification on the Xiaomi Pad 7.
It does not exercise AppleMediaServices or either catalog.
[MinimalAppleACM hardware scope](https://github.com/UniXNU/UniXNU/pull/364).

On the X910, Apple Books showed a localized home feed with free books,
new releases and cover art behind its first-launch welcome sheet while
signed out. Its process logged two CFNetwork HTTP 200 response records,
one AMS HTTP 500 and two token encoding failure records. This shows
the recorded AMS failure can coexist with a populated native home feed.
The responses were not correlated with individual covers, and the
welcome sheet prevented qualification of the requested book detail.
Podcasts also reached its welcome sheet. Its catalog remains unverified.
[Apple Books control item](https://books.apple.com/es/book/don-quijote-de-la-mancha/id6752668856),
[Apple Podcasts control item](https://podcasts.apple.com/es/podcast/entiende-tu-mente/id1229124446).

The repeat captured App Store Today, Music foreground, the Bach artist view
and Apple Books Home in the same boot. App Store, Music and Books all
logged an AMS 500 for the same HTTPS host and path. Books again showed a
populated home feed, with seven HTTP 500 error records, fourteen
media-token encoding failure records and one CFNetwork HTTP 200 record.
The host and path are shared. HTTP methods, parameters and response
bodies were outside the comparison. The Books result narrows the
diagnosis because that failure is insufficient on its own to explain why
the other two apps display no content.

After the Books check, the helper stopped exactly the two failing apps
and opened fresh App Store and Music processes with the network warm.
Both showed “No se puede conectar” and logged the same failure labels.
StoreKit still had no storefront and the public bag returned HTTP 200.
This tests app-process startup timing. The original daemons and their
state remained in place during the restart.

The first CFNetwork lifecycle capture showed one App Store Today HTTP 200
reported as a network response and three 304 summaries marked as cache
hits. Music foreground showed two cached 304 summaries and a cached 200 in
`itunescloudd`. The Bach capture showed a network 401 and 500 in Music
and a network 500 in `itunescloudd`. Books showed 30 cached 200 summaries
and several network responses while the feed was visible. Its log capture
hit the recording cap. These are log counts, and the Books capture does
not prove a fresh catalog fetch. The first helper build collected the
statuses but missed CFNetwork's angle brackets around the task number,
so those records do not establish which task completed with an error.

With the corrected task parser, App Store Today, Music foreground and the Bach
artist view each captured one task with a network HTTP 401 and an error
completion. The HTTP 500 responses belonged to other tasks that
CFNetwork marked as completed without transport error. That mark does
not make the HTTP response successful. Books had no observed 401 or
task error in its bounded sample, with 30 cached HTTP 200 statuses and the
home feed visible. Its log cap was reached again. This comparison moves
the diagnosis toward the specific request ending in 401. The task
summaries do not identify its host, URL, headers or whether it is the
main catalog request. Each of the three failing samples also recorded
one `NSURLErrorDomain -999` cancellation. The current report does not
bind that error code to the same task as the 401.
The arm64e helper built and all 166 host tests passed. The tablet
returned to TWRP with all five original ESP files verified after both
CFNetwork rounds.

## Public storefront directory and native request attribution (2026-12-10)

Apple's public bag lists separate URLs for the storefront directory,
the unpersonalized product lookup and the public entry point for the
media token service. The helper classifies these routes separately and
avoids associating an HTTP status with a URL when a log entry contains
multiple URL fields. The host test covers the published route spellings,
ambiguous nested errors and preservation of the fixed-label output.
[Apple's public bag](https://bag.itunes.apple.com/bag.xml).

On the Mac, a standalone GET of the directory returned HTTP 200 and a
plist with 174 storefront entries. The X910 also received HTTP 200
and 88,869 bytes for the same public request before launching the apps.
StoreKit still reported no storefront in the helper at the start and
end of that boot. The public directory request does not assign a
storefront to this device.

The four original views again logged HTTP 500 under the iTunes host
family. None of the captured failures matched the named public
storefront, lookup or media-token routes in this initial classifier
test. The native initializer separately reproduced
`AMSErrorDomain 12` at `hardware_info`, with original status
`-42053`, when called without requesting a signature. The initializer
error and the HTTP errors are separate observations.

The next on-device capture compared the HTTPS host and path across the
four views using numbers assigned within that boot. The App Store Today
view, the Apple Books listing, Music Home and the Bach artist view all
reported HTTP 500 for the same host and path. `itunescloudd` reported
one 500 for that destination and one for a second destination. Query
strings and HTTP methods were outside the comparison. Neither host
matched the labels for the published storefront, product lookup or
token origin. The standalone initializer again returned the local
hardware-information failure, with no HTTP 500 attributed to that probe.
Both original apps still showed empty views. TWRP and the five original
ESP hashes were verified after both boots.

A full comparison against the public bag found that neither of those
origins and neither exact host/path pair appears in that response.
The helper extracted 139 iTunes URL pairs from the bag received by the
X910. The first attempt failed to decode Apple's XML envelope in the
diagnostic reader. The corrected reader handled it on the Mac and on
the tablet. These observations cover that public response. App-specific
profiles can use different endpoints.

The mobile user's configured region was Spain, while the root user's
global preferences had no region. The previous helper calls ran as root.
`amsengagementd`, `adid`, `fairplayd.A2`, `storekitd`, `amsaccountsd`
and `itunescloudd` were running without a matching disabled-job entry
during the comparison. The camera confirmed that the native App Store
and Music still showed their failure states.

A second hardware round used fresh helper processes to run the public
StoreKit getter. One ran as root. The other dropped to UID 501 and
re-executed the helper with the mobile home before calling StoreKit.
Both returned no storefront before the two apps opened and after testing
both catalogs. The comparison controls the UID, home and previous helper
framework state. It does not duplicate each app's bundle or launch
context. The configured system region and the previous probe's root UID
do not explain the missing storefront in this measurement.
The public Apple bag returned HTTP 200 before and after the UID check,
and both native apps still showed their failure states. After both
rounds, the X910 returned to TWRP and the five original ESP hashes were
verified. The arm64e helper built and the 166 host tests passed.

Apple describes `SKPaymentQueue.storefront` as a cached, device-specific
value that can be absent. Its absence is an observation about the store
cache. It does not show which request populates the cache or why the
catalogs are empty.
[Apple's StoreKit storefront explanation](https://developer.apple.com/videos/play/wwdc2019/302/?time=129).

On a physical iPhone running iOS 16.7.11, published measurements found
that the App Store fetched a service token while signed out. The
study names the public token endpoint. The device and iOS build
differ from the X910, so this is a reference for the existence of a
signed-out token request.
[Trinity College Dublin App Store measurements, §IV-C2](https://www.scss.tcd.ie/Doug.Leith/pubs/appleappstore.pdf#page=9).

OneiOS revision `00792d13` still separates an App Store launch from
catalog validation on a phone. It lists browsing and Apple Music as
unverified. ASoftware's public test and HakiOS's catalog documentation
remain at the revisions previously reviewed.
[OneiOS userland results](https://github.com/akshaynexus/OneiOS/blob/00792d13abf745860623945a90403c0ebbefe4d4/docs/userland.md).

OneiOS fixed an independent Mach-O section parsing issue that read the
relocation offset as the section file offset. The X910's UniXNU
`native_prelink.py` already reads the file offset from byte 48. Its
native prelink and fileset emitter tests passed on the host. This
eliminates that specific source change as a candidate for the X910.
HakiOS's later packaging revision `81aa0e7c` still has the same App
Store report as `2e13283f`.
[OneiOS parsing fix](https://github.com/akshaynexus/OneiOS/commit/7b76d95ceb312bba1ef534426669e1ccfa401137),
[HakiOS report at the packaging revision](https://github.com/oosexgang/hakios-xnu-kernel/blob/81aa0e7c76d9a6ff1242a58c4d3dc1709766fe8e/tools/sapd/README.md#app-store-catalog).

## Other 24A446 ports and signed-out request tracing (2026-12-10)

DroidVM boots iPadOS 27.0.1 (24A446) on a OnePlus Pad Pro, with
networking and persistent Data. Its progress report puts the App Store
out of scope. The 24A446 guest configuration disables `fairplayd.A2`
at startup. The Switch OLED iPadOS port also puts the App Store and
FairPlay out of scope.
[DroidVM progress](https://github.com/Droid-VM/droidvm-meta-repo/blob/1b5dda8432283eca768d0945c134715199f21936/PROGRESS.md),
[DroidVM boot policy](https://github.com/Droid-VM/UniXNU-droidvm/blob/283f251a9d14227f4e773e7b7396e81b1ee91df2/package/DroidVMBootArgs27.c),
[Switch OLED status](https://github.com/brunostjohn/ios-on-switch-lmao/blob/main/docs/what-works.mdx).

The OneiOS S25 Ultra documentation distinguishes launching the store
from verifying account services. It describes a crash in v0.1.61 and
lists the fixes expected to let the app launch on the newer hosted build.
The project README still marks account compatibility as pending a phone
test. The X910 already opens the native storefront UI. The base S25
24A446 tests in the same OneiOS notes report hardware bring-up.
[OneiOS S25 comparison](https://github.com/akshaynexus/OneiOS/blob/main/docs/s25.md),
[OneiOS feature status](https://github.com/akshaynexus/OneiOS#in-progress).

OneiOS's survey cites a Pixel 5 implementation on iOS 16.7.16.
The Pixel 5 repository documents a replacement signer and changes to
App Store requests. Its public device status lists native App Store
sign-in as missing. This provides a separate older reference for the
modified request path. It provides no evidence that the original
iPadOS 27 hardware-information query succeeds or that Music renders.
[OneiOS survey](https://github.com/akshaynexus/OneiOS/blob/main/docs/references.md),
[Pixel 5 store notes](https://github.com/DenialOfGravity/ios-redfin/blob/1512830169aa74cc786207ff43ab09661fd1aa8c/phone/store/README.md),
[Pixel 5 device status](https://github.com/DenialOfGravity/ios-redfin/blob/1512830169aa74cc786207ff43ab09661fd1aa8c/docs/devices/redfin.md).

A closer match for the Xiaomi rear-display clue is the November 16
demonstration posted in the Xiaomi 17 Pro Max gaming thread. The port
author described a custom clock and music player for the rear display.
The same author's November 17 progress thread identifies that version
as iOS 16.5 and discusses App Store work as still ahead. The posts give
no confirmed Apple Music catalog or subscription result.
[Rear-display demonstration](https://www.reddit.com/r/hackios/comments/1xvhp91/gaming_xiaomi_17_pro_max/),
[iOS version and service status](https://www.reddit.com/r/hackios/comments/1xyiv5m/messages_xiaomi_17_pro_max/).

The separate public `ios-popsicle` port boots iOS 16 on the same Xiaomi
17 Pro Max model. Its FairPlay experiment returns an unsupported error
to avoid waits in dependent system services. Its notes record no native
catalog success. The X910 already receives native replies from the
original daemon, so that experiment addresses a different failure.
The Xiaomi 13 Ultra 24A446 port is host-checked only, and the Xiaomi Pad
7 Pro 24A446 record ends during early system bring-up.
[iOS Popsicle status](https://github.com/OctoDevStudios/ios-popsicle#status),
[iOS Popsicle bring-up notes](https://github.com/OctoDevStudios/ios-popsicle/blob/main/docs/EXPERIENCE.md),
[Xiaomi 13 Ultra status](https://github.com/markakash/UniXNU-ishtar),
[Xiaomi Pad 7 Pro results](https://unixnu.com/devices/muyu).

The owned helper now starts Music tracing before app launch. It records
fixed failure labels and CFNetwork transport events for Music and
related daemons. The App Store trace uses the same transport classifier.
The report keeps fixed process labels, counts and HTTP status codes.
Traffic in a process can serve multiple features. Neither a response
code nor an absent log entry proves what happened to a specific catalog
request.

On the X910, standalone HTTPS requests to the Apple Books product page
and Bach artist page both returned HTTP 200 with response bodies. During
the native Today capture, CFNetwork logged one HTTP 200 and two HTTP 500
responses in App Store. The camera showed “No se puede conectar”, and
StoreKit reported no storefront both before and after the Today launch.
The Music home and artist capture logged eight token encoding failures
in Music and three in `itunescloudd`. Two Music CFNetwork tasks finished
with errors, and the capture contained no matching HTTP response event.
Music showed “Sin contenido”. The failure labels are counts of matching
logs, and multiple logs may describe one request.

The test demonstrates that the App Store process can receive HTTP
responses. The observed 500s are unattributed to a service in this first
capture. The helper build and package checks passed, and the tablet
returned to TWRP with all five original ESP hashes verified.
Apple's Spanish status feed listed a resolved App Store and Apple Music
outage from 01:37 to 06:55 CET on December 9. It listed no ongoing
incident for those services when queried during the December 10 tests.
[Apple System Status](https://www.apple.com/es/support/systemstatus/).

The follow-up split the four native views into separate captures.
The AMS errors associated HTTP 500 with the `itunes.apple.com` host
family in all four. An AMS error may repeat in several logs, so these
counts do not identify distinct requests.

| Native view | HTTP 500 error records | Media-token encoding failures |
|---|---:|---:|
| App Store Today | 2 | 3 |
| Apple Books listing | 1 | 2 |
| Music home | 3, including 2 from `itunescloudd` | 9 |
| Bach artist page | 1 | 2 |

StoreKit reported no storefront both before and after the follow-up.
The service family is shared, but it does not identify a single endpoint
or establish why it returned 500. The tablet returned to TWRP and the
five original ESP hashes were verified after the follow-up as well.

A third boot reproduced all four AMS counts. The fixed path classifier
could not identify the iTunes operation in any of the four captures.
The public Apple bag returned HTTP 200 before and after the tests.
The camera confirmed the Apple Books page still showed “No se puede
conectar” and the Music artist view still showed “Sin contenido”.
StoreKit stayed absent. The helper compiled for arm64e, the host
suite passed 166 tests and the X910 returned to TWRP with all five
original ESP hashes verified.

The HakiOS revision `2e13283f` leaves its App Store test document
byte-for-byte identical to `f9ef8c6c`. The current public notes still
describe the modified request path for the demonstrated catalog, with
no comparable result for Apple Music.
[HakiOS App Store observations](https://github.com/oosexgang/hakios-xnu-kernel/blob/2e13283f2a61d467f7f332f02e1ac8e5f76b07f5/tools/sapd/README.md#app-store-catalog).

## Galaxy S25 source comparison and app registration (2026-12-10)

Inspected ASoftware's public source at `af739c6c98c6`. Its December 7
catalog result on 24A446 uses its hosted iPhone runtime, a replacement
request signer and changes loaded into the App Store and media daemons.
That result establishes that Today and Search displayed real catalog
content on the S25. It does not show the original device-information call
succeeding or Music rendering its catalog. Sharing a build number with the
X910 does not make the iPhone and iPad runtime images interchangeable.
The engine report says Galaxy S25, while the Android release notes identify
the tested phone as the S25 Ultra. This is one project report, not two
independent hardware confirmations.
[ASoftware's catalog result](https://github.com/alpersamur3/asoft-hosted/blob/af739c6c98c68dc20a7429ae6aa9293ef10efcaf/sapd/asoft/README.md#shown-on-a-phone),
[ASoftware's release notes](https://github.com/alpersamur3/asoft-ios-android/releases/tag/v0.1.8).

The portable part is a LaunchServices diagnostic. ASoftware's staged-app
patch uses the same read-only `/Applications` union as X910. A later patch
accounts for filesystem and file IDs when deciding whether to reuse the
LaunchServices database, after finding that a remounted union left stale
bundle records in its hosted runtime. The reported failure affected
Settings and CommCenter. Neither patch is presented as the catalog fix.
X910 already exposes the original bundles in `/Applications` and normally
rebuilds the database. A temporary helper checks whether the App Store and
Music proxies are marked as installed system apps and resolve to the file
nodes at their canonical paths. Settings is the control. The helper does
not register apps, alter the database, or read account data.
[Staged-apps patch](https://github.com/alpersamur3/asoft-hosted/blob/af739c6c98c68dc20a7429ae6aa9293ef10efcaf/kernel/hosted-patches/0035-staged-apps-on.patch),
[LaunchServices node patch](https://github.com/alpersamur3/asoft-hosted/blob/af739c6c98c68dc20a7429ae6aa9293ef10efcaf/kernel/asoft-patches/0089-ls-store-nodes.patch).

In the X910 hardware run, all three proxies reported an installed system
app with a canonical bundle URL and matching file node, before opening
Today, after Today, and after the Music artist request. This checks how
the helper resolves the three records. It does not inspect the database's
audit-token lookup. StoreKit still reported no region. `adid`, `storekitd`,
`jetpackassetd`, `appstored` and `amsaccountsd` were running, with no matching
entry in the disabled-jobs list. Process liveness does not establish that
the services completed their requests.

The public Apple bag returned HTTP 200 before and after the round. The
App Store still showed “No se puede conectar”, and Music showed no artist
content. App Store recorded six `guid_bag_absent` mentions and three media
token encoding failures. Music recorded two media token encoding failures.
The LaunchServices finding gives no basis to install the S25 cache patch
as a catalog fix on the X910.
The diagnostic helper built for arm64e, passed the loader simulation, and
ran on hardware. TWRP and the five original ESP hashes were verified after
the run.

## Signed-out StoreKit comparison and Galaxy S25 reference (2026-12-10)

ASoftware documents a December 7 test on a Galaxy S25 running iOS 27
build 24A446. The original Today and Search tabs showed the catalog without
an Apple Account. The test used an alternate signer and hooks in the App
Store and its daemons. This demonstrates catalog rendering with a modified
request path on the same build number. The report does not verify the
original FairPlay hardware query or the Apple Music catalog.
[ASoftware's hardware report](https://github.com/alpersamur3/asoft-hosted/blob/main/sapd/asoft/README.md#shown-on-a-phone).

The public report for XBAKUX's Xiaomi describes correcting a 27.0/27.2
patch mismatch. It provides no source revision for the reported working
runtime. OneiOS documents an unresolved storefront on the S24 Ultra,
and the Scion project does not report an App Store implementation.
[Xiaomi developer report](https://nitter.gq/XBAKUX2/status/2128336059868041703),
[OneiOS observations](https://github.com/akshaynexus/OneiOS/blob/main/docs/userland.md#4a-app-store-and-fairplay-the-fairplayiokit-bridge---patch-fairplay),
[Scion status](https://scion-project.github.io/#problems).

Measurements published by Trinity College Dublin identified the output of
the corresponding hardware-information call on a real iPhone 8 running
iOS 16.7.11 as a device identifier used by the signing session. This helps
distinguish the FairPlay query from a locale lookup. It supplies neither
the iPadOS 27 reply format nor the condition causing the X910 failure.
[Hardware identifier study, section 7](https://www.scss.tcd.ie/doug.leith/pubs/iphone_identifiers.pdf#page=8).

On the X910, both the legacy StoreKit storefront getter and StoreKit 2's
public `Storefront.current` returned no region, before and after opening
Today. Both were called from the temporary diagnostic helper. The camera
showed “No se puede conectar” in Today and no artist content in Music
after opening Johann Sebastian Bach. The public Apple bag returned HTTP
200 before and after both samples. App Store recorded three native Mescal
session failures and three token encoding failures, and Music recorded
two of each. The two StoreKit results leave the source of the missing
region unresolved. They do rule out a result confined to the older API.

The installed Music executable, Info.plist, Assets.car and signature
resources matched the original 24A446 volume by SHA-256. The main arm64e
dyld cache header's UUID and file size matched the corresponding stock
Cryptex at all three checked runtime paths. The temporary helper addon
was removed after the test and the five original ESP hashes were verified
in TWRP.
[StoreKit 2 `Storefront.current`](https://developer.apple.com/documentation/storekit/storefront/current).

## App Store Today and product request (2026-12-10, App Store-only round)

Booted the original catalog-test set from TWRP and waited for current UTC
and public Apple HTTPS. Both Today and the GarageBand product page showed
“No se puede conectar”. The capture recorded two prewarm mentions in the
original `jetpackassetd`, six skipped-GUID mentions and six `AMSErrorDomain 2`
mentions in the original App Store. No catalog response was confirmed.

The original media-token subprofile returned the signing configuration
URL successfully. The separate generic Music-profile `bag-url` lookup
returned `AMSErrorDomain 204`. A missing value in that probe does not
establish that the App Store's signing configuration is missing. The
five original ESP hashes were verified after the first round.

Added an owned helper probe for StoreKit's device storefront getter, and
fixed-label cross-process tracing for prewarm, GUID, bag, storefront and
App SSO events. This inspects the native query without signing in or
initiating a transaction. The helper received no storefront from StoreKit
before and after opening Today. StoreKit ran in the helper's context.
The original App Store recorded six `guid_bag_absent` events because its
request encoder lacked a bag, and recorded three Mescal session failures
and three token encoding failures in the same capture. `jetpackassetd`
logged prewarm activity. Today and the direct product page stayed empty.

At runtime iPadOS reported 27.0.1 (24A446). The original App Store
executable, `Info.plist`, `Assets.car` and code resources matched the
read-only stock volume exactly, as did `jetpackassetd`, `storekitd`,
`appstored` and `amsaccountsd` at their original executable paths.
The temporary helper addon was restored to the five original ESP hashes.
[Apple StoreKit storefront getter](https://developer.apple.com/documentation/storekit/skpaymentqueue/storefront).

A separate boot asked the original App Store bag profile for the public
country key before opening Today. It completed with `AMSErrorDomain 204`.
StoreKit still returned no storefront in the helper's context. The native
Accounts framework resolved the commerce account type. A read-only XNU
signing status query reported valid, platform and signed flags for App Store,
`jetpackassetd`, `storekitd`, `appstored`, `amsaccountsd`, `fairplayd.A2`
and SpringBoard. Those checks leave request initialization and device
information as distinct failures to diagnose. The isolated test addon was
removed and all five original ESP hashes were verified.

A bounded Mach observation on the same source-built port reproduced the
native initializer's `AMSErrorDomain 12` at `hardware_info` twice, with
public HTTPS returning 200 and StoreKit still reporting no storefront.
The original daemon's short reply was delivered successfully each time.
The reply had the standard short MIG layout, and its status was outside
the observer's allowlist of generic MIG and kernel results. Both captures
were complete and unsaturated. This distinguishes delivery from the
application-level result without assigning semantics to the opaque status.
Today remained blank during the visual sample. The original boot set was
restored in TWRP and verified by all five ESP hashes.

## Signed-out catalog retest on the X910 (2026-12-10)

Booted the installed 24A446 catalog-test set from TWRP. Initially the tablet
accepted authenticated LAN commands and displayed the November 20 clock.
Both the public bag and a separate Apple HTTPS request failed with
`NSURLErrorDomain -1009`. After automatic synchronization, the helper
confirmed Wi-Fi, default IPv4 route, DNS, resolution and TCP connectivity.
The public Apple bag and the Spanish iTunes Search API lookups for Apple
Books and Johann Sebastian Bach all returned HTTP 200 on iPadOS. The host
control decoded the matching app, artist and album metadata from Apple.
[Apple's public Lookup API](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/LookupExamples.html).

The native App Store displayed “No se puede conectar” after opening the
Apple Books listing. Music opened signed out and rendered no catalog after
opening the Bach artist link. The successful lookup and clock controls
place the remaining failure inside the native app/service path. The earlier
matched X910 run recorded `AMSErrorDomain 204`, `301` and `314`, while the
physical Apple control rendered both entries. Authentication, 2FA,
entitlement recognition, redownload and subscription playback are pending.

A second boot reproduced the YouTube launch failure with public HTTPS up.
It also reached both original apps' diagnostic streams. App Store produced
73 events and no classified failure records, and Music produced no events.
The second capture does not establish a new terminal AMS code. TWRP and
the five original ESP hashes were verified after both boots. The offline
classifier recovered the two `mescal_session_failed` and two
`token_encoding_failed` labels per app from the earlier matched run.

A later signed-out run of the same kernel reproduced `AMSErrorDomain 204`
in the native bag value query while the bag reported loaded and unexpired.
The original Mescal initializer returned `AMSErrorDomain 12` at
`hardware_info`. The clock was current and the public bag returned HTTP 200.
The initializer probe made no signature request.

XBAKUX identified the Xiaomi 17 Pro Max and described a custom rear-display
widget implementation in November. On December 4 the author reported a
working native App Store catalog on iOS 27.0, followed by installs, and said
that 27.2 patches had been mixed with a 27.0 build. HakiOS posted an install
demo on December 5. The Xiaomi port had no public repository in the announcement.
These are author-reported milestones. Paid redownloads and licensed Apple
Music playback remain unverified in the cited material.
[Rear-display post](https://xitter.cf/hacki_os/status/2122233378498105426),
[Xiaomi iOS 27 report](https://nitter.gq/XBAKUX2/status/2128336059868041703),
[HakiOS install demo](https://nitter.gq/hacki_os/status/2129136147641106601).

HakiOS now defaults to `common` (`f9ef8c6d90ca`), while `main` still
points to the older tree recorded below. The `common` documentation reports
a Darwin 27 Today catalog test with an alternate signer and store hooks.
That test uses a synthetic media token and skips App SSO validation. Its
transferable diagnostic clue is `jetpackassetd` fetching the Today packs.
The original `jetpackassetd` and `storekitd` were both running on X910 with
public HTTPS up. The HakiOS catalog test does not qualify Apple Account,
paid redownload or licensed playback on the X910.
[HakiOS common catalog test](https://github.com/oosexgang/hakios-xnu-kernel/blob/f9ef8c6d90ca837098bf36843eb4d4ff9713e909/tools/sapd/README.md#app-store-catalog).

Both local stock volume inputs report iPadOS 27.0.1 build 24A446 and
contain the 10,956,480-byte QuartzCore default Metal library. The installed
catalog-test addon inventory has no replacement App Store, Music,
AppleMediaServices, FairPlay, StoreServices or QuartzCore paths. The actual
framework and launchd inputs resolved at runtime still need a matched-build
comparison.

OneiOS's December 5 S24 Ultra run on 24B156 also observed HTTP 200 beside
a stalled store. Its logs describe delayed JetEngine prewarm and a missing
storefront in an earlier run. Those are comparison points for the native
request lifecycle. The hosted OneiOS image uses a different boot and GPU
stack. [OneiOS hardware observations](https://github.com/akshaynexus/OneiOS/blob/main/docs/userland.md#4a-app-store-and-fairplay-the-fairplayiokit-bridge---patch-fairplay).

Scion documents iOS 27 boot on the Exynos Galaxy S9, with Apple services
unavailable. The original ios-sweet bring-up covers iOS 16.7.16 on the Redmi
Note 10 Pro, with CPU rendering. The X910 maintainers' Ubuntu port is the
closest real-time clock reference. It restores UTC from the PMIC with an
OS-local anchor, which may help qualify the iPadOS clock independently of
Wi-Fi. The X910's current pilot uses an older diagnostic clock handoff.
[Scion](https://scion-project.github.io/),
[ios-sweet](https://github.com/dipa-studio/ios-sweet),
[SM-X910 Ubuntu RTC validation](https://github.com/agcarbajo/ubuntu-galaxy-tab-s9-ultra/blob/main/docs/resolute-followup-20261018.md).

## X910 Apple Account entry without signing in (2026-11-20)

The installed iPadOS 27.0.1 catalog-test build booted with current UTC and
the public bag answered HTTP 200. Settings opened the native Apple Account
sheet. The camera captured both sign-in options, including manual sign-in.
The original `akd`, `adid`, `apsd`, `accountsd` and `securityd` processes
were present before and after opening the sheet. All five historical
synthetic Keychain fixtures (`ak`, `akpu`, `aku`, `ck`, `cku`) read back
with status 0 and the expected value. The sheet and the read test establish
local prerequisites. Account authentication, 2FA persistence, catalog
rendering, downloads and licensed playback remain unverified on X910.

The live test now uses the shared read-only preflight to identify the
SM-X910 and compare the five files by name. The existing use28 hash
requirement remains in effect for that entry point. The hardware check
above explicitly matched the installed experimental set before booting.
The tablet returned to TWRP, with the same five ESP hashes confirmed.

## X910 matched public catalog test (2026-11-20)

The previous signed-out X910 round on iPadOS 27.0.1 (24A446) opened the
original apps and submitted the same Apple Books and Johann Sebastian Bach
links used on the physical iPad Pro control. The public bag endpoint
returned HTTP 200. The native AMS bag value lookup finished with
`AMSErrorDomain 204`. Both app traces recorded Mescal session and
media-token encoding failures, including `AMSErrorDomain 301` and `314`.
The round did not verify catalog rendering, account sign-in, downloads,
or licensed playback. The working reference iPad also logged signature
absence messages.

The corrected, read-only ADB preflight verified the tablet in TWRP. The
boot model was `SM-X910` and the recovery product model was `SM-X710`.
All five ESP files matched the local artifacts from the matched catalog
trial. The trial remains installed and all five files differ from the
approved use28 set. The ESP was unmounted after the probe. The tablet
stayed in TWRP throughout this verification.

## What the HakiOS and XBAKUX references establish (2026-11-20)

- HakiOS reported 2FA and persistent Apple Account sessions on iOS 16.5.
  On November 16 it announced an App Store fix. The attached screenshot
  shows the App Store and Apple Arcade welcome sheet with a Continue
  button. The post provides no catalog item, completed install, build
  number or playback test. Asked whether GitHub had the change, HakiOS
  said it would come soon. [Authentication announcement](https://t.me/oosexgangdevs/163),
  [App Store announcement](https://x.com/hacki_os/status/2122233378498105426),
  [GitHub availability reply](https://x.com/hacki_os/status/2122235054902665507).
- XBAKUX posted an Apple Account settings screen and identified his device
  as a Xiaomi 17 Pro Max. His reply about iOS 26/27 addressed signing in.
  He reported using 16.5 and described later-version compatibility as
  untested. HakiOS separately announced an iOS 27.2 boot. None of those
  posts establishes App Store downloads or Apple Music playback on 26/27.
  [Account screenshot](https://x.com/XBAKUX2/status/2123786883729854910),
  [Version reply](https://x.com/XBAKUX2/status/2123810972544483816),
  [iOS 27.2 boot announcement](https://t.me/oosexgangdevs/161).
- The public kernel branches examined were `main` (`63fc2b4`, November 6),
  `mtk` (`a962798`, November 10) and `legacy-hackios` (`8851317`, October 26).
  The separate userland repository points to the merged tree. The main
  branch removed the October store experiments in `698b648`. The November
  Store announcement still has no identified source revision. The older
  account-authentication run is preserved in GitHub activity, as described
  below. [Public kernel](https://github.com/oosexgang/hakios-xnu-kernel),
  [Userland](https://github.com/oosexgang/hackios-xnu-userland),
  [October removal](https://github.com/oosexgang/hakios-xnu-kernel/commit/698b648).
- The public HakiOS Keychain probe tests adding, reading and deleting a
  test item. X910 already recorded persistence across a reboot and native
  anisette, with a software-only Keychain. Those checks establish local
  prerequisites. Account sign-in and 2FA persistence remain unverified on
  X910. [HakiOS Keychain test](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/userland/src/keychain_test.c).
- The October HakiOS trace on 16.5 observed `fairplayd.H2` exiting without
  a measured IOKit call. X910 has observed successful IOKit calls in
  `fairplayd.A2`, and its native helper reached the hardware-information
  step and returned `-42053`. Use these observations as separate
  baselines. In the matched X910 catalog run, both apps recorded
  `mescal_session_failed` and `token_encoding_failed` alongside the
  signature-absence label. The physical A2 iPad rendered the same items
  despite signature-absence messages in both apps. Continue comparing
  the exact catalog item and the terminal media-token outcome. Record
  account persistence, catalog rendering, installation and licensed
  playback as different results. [October HakiOS daemon measurement](https://github.com/oosexgang/hakios-xnu-kernel/commit/3fe27fa49102de16fade353c3aa8344c410ad053),
  [X910 IOKit observations](../../docs/notes/x910-fairplay-iokit-observed-20261113.md).

### HakiOS 16.5 authentication changes recovered from GitHub activity

HakiOS's November 6 MediaTek experiment, run 480, recorded Settings
accepting a password and a 2FA code, followed by writes of account tokens
to the Keychain. It combined adaptations for activation, account Keychain
storage and the rendering of the 2FA sheet. The experimental changes also
relaxed security checks. The commit reports the outstanding device-certificate
failure in APNs and explicitly leaves App Store media and iCloud push
unsupported. GitHub activity records a force-push to the clean MediaTek
snapshot, which explains why the experiment was absent from the current
branch. This is evidence for the older sign-in result. App Store downloads
and Apple Music playback are still unverified in that run.
[Run 480 commit record](https://github.com/oosexgang/hakios-xnu-kernel/commit/ec435f4cad9cb929c6f9a993eb14fbbf96fb60e5),
[Upstream branch activity](https://github.com/oosexgang/hakios-xnu-kernel/activity).

The transferable packaging check was whether the iPadOS build has the
original QuartzCore shader library. The two stock 24A446 images each
contained `QuartzCore.framework/default.metallib` (10,956,480 bytes) when
mounted read-only on the Mac. This verifies the input resource. Rendering
the full 2FA flow on the installed tablet is still untested. Enabling
`apsd` in HakiOS's earlier public test resolved local Mach service lookup
failures while external push remained unavailable. X910 already sees the
original daemon running, and its older November 12 archives do not
establish a successful APNs connection. [HakiOS APNs test](https://github.com/oosexgang/hakios-xnu-kernel/commit/53369c7d712021623a2347012bfd800416407a74).

The Xiaomi 13 `fuxi` port provides a comparison on the same SM8550. Its
published iOS 16.7 track documents local boot and hardware bring-up. The
repository provides no working Apple media service reference. The
current X910 failure still has a narrower reproduction on 24A446:
public HTTPS and native Mach message delivery succeed, then the stock
hardware-information request returns `-42053` in the helper. Improving
the diagnostic requires a successful native capture of the same request
under comparable conditions, with receipt of catalog content as the
positive control. [Xiaomi 13 reference](https://github.com/bangprovn/ios-fuxi/tree/27f6a31c8b27c6f9127f9cf27092968422579ccf).

## Physical iPad Pro 2018 reference with A2 (2026-11-20)

The paired USB reference reported iPad8,1, iPadOS 18.0 (22A3354), and an
active `fairplayd.A2` in the process list. No developer image, jailbreak,
account change, or profile change was needed for the reference
capture. The trace included both original apps and fixed bag and
media-token labels in each. App Store and Music recorded 28 and 15
occurrences of “No Mescal signature was generated,” respectively. The
fixed classifier detected neither a hardware-info error nor media-token
encoding failure in the sample.

The same daemon suffix on authentic hardware makes this a closer control
than the H2 iPhones for interpreting those messages. Different iPadOS
builds still leave protocol and implementation differences. The trace
does not establish that the original iPad executed an identical
hardware-information call. The owner confirmed that the Apple Books
listing and Johann Sebastian Bach artist page both rendered on the iPad.
The native storefront control therefore succeeded on a physical A2 iPad
despite the signature-absence messages. Prior X910 App Store rounds used
Numbers.

A second USB capture on the same paired iPad recovered 7,703 App Store
and 1,883 Music log entries across two partial samples. The device closed
the log stream during the capture. The owner confirmed that both catalog
views worked. App Store logged 28 signature-absence messages and Music
logged two. The sample contains no explicit hardware-information return,
Mescal session failure or media-token encoding failure. In the X910
comparison each app logged two Mescal session failures and two media-token
encoding failures. This establishes a working catalog control and leaves
the exact result of the iPad's hardware-information query unobserved.

## Non-jailbroken iPhone SE reference (2026-11-20)

The paired iPhone SE (2nd generation, iPhone12,8) reported iOS 26.1 build
23B85 and no configured supervision. The read-only USB log relay sampled
both original apps and the original `fairplayd.H2` without installing a
developer image, changing profiles, updating, or altering account state.
The fixed classifier saw 13 App Store and six Music occurrences of
“No Mescal signature was generated.” It saw neither the hardware-info
error nor the token encoding failure labels in the sampled logs. The
signature-absence phrase alone is therefore insufficient to identify the
X910 failure. There was no visual catalog qualification in this sample.

Apple's managed software lookup catalogue lists iOS 27.0.1 build 24A446
for iPhone12,8 with an asset expiration of 2027-01-24. Its public set did
not offer that build, and the published restore IPSW is unsigned. The
managed catalogue establishes eligibility metadata, not an observed
Settings offer or a successful upgrade for this phone. No supervised
enrolment or update was attempted.

## Paired USB comparison with iPhone 11 (2026-11-20)

The owner's iPhone 11 reported iOS 16.1.2 (20B110) over its existing USB
pairing. Its active service was `fairplayd.H2`; the X910 runs
`fairplayd.A2`. A temporary Apple developer image let the Mac bring up
both original apps. The App Store view contained an app offer. The Music
capture showed the library view, so it did not validate the public
Music catalog.

The owner subsequently confirmed that Music showed personalized
recommendations with their existing account. The account remained
signed in, and the follow-up did not read account values. A short USB
log sample showed Music activity but no matching hardware-info, bag or
media-token stage. This is a working signed-in iPhone control, not a
matched capture of the failing signed-out X910 request.

A bounded log sample collected events from both apps and fairplayd.H2.
The fixed-label classifier recorded none of the tested hardware-info or
Mescal errors. This does not establish that iOS 16 ran the same request as
iPadOS 27 or that the corresponding signing operation succeeded. Only
process counts and fixed error labels were retained in metadata. The
developer image was unmounted and no account state was changed.

## Native Mescal initialization fails before SAP

A signed-out test called the stock `AMSMescalFairPlay` initializer through
the helper without requesting a signature. The installed helper retains
its existing authorization. The initializer returned AMSErrorDomain 12.
The first classifier used the standard NSError failure reason and could
not distinguish the two branches. The framework stores its reason in
`AMSFailureReason`. A follow-up classified that field locally without
exporting it. It confirmed `hardware_info`, before the original SAP
initialization step, with HTTP 200 from the public bag.

This reproduces the failed hardware-information stage outside the two
storefronts under the helper's own process context. It does not establish
which device attribute or dependency failed or prove that every storefront
request follows the same branch. The original apps remain unqualified
for catalog loading or use with a real account.

A capture limited to the helper process identified the original
hardware-information return as **-42053** in that process. The previous
Music request had reported **-42184**. These statuses are observations
from different caller contexts.

A bounded kernel observer captured four completed `mach_msg2_trap` calls
with return 0 on the helper thread during its original initializer call.
HTTPS returned 200 and the same hardware-information error remained.
The trace inspects only the Mach trap number and transport status. It
does not identify the destination or the application-level reply.
The observer reported no overflow and recovery was confirmed.

In the next signed-out control, the original `fairplaydeviceidentityd`
process was already running and the helper obtained its registered Mach
service. There was no matching entry in the disabled-jobs list. The
native helper initializer returned -42053 both before and after that
read-only lookup, with HTTP 200 from the public bag. This rules out the
simple missing-or-disabled-service explanation. It does not demonstrate
that the initializer sent to that service.

The receiver observation then saw ten successful-copyin send paths
during the same helper initializer call. Two ports belonged to
`fairplayd.A2`, two to launchd, four to other user processes, and two
had no identifiable user receiver. There was no matched
`fairplaydeviceidentityd` receiver in that span. Four Mach traps returned
zero, the trace was unsaturated, and the caller still logged -42053.
A resolved destination is a routing observation. It does not expose
the reply status or distinguish a daemon rejection from a subsequent
client-side interpretation.

The follow-up counted selected BSD failures in the original daemon
while the helper's request thread was armed. It reproduced HTTPS 200,
the same -42053, and two sends to the daemon. No ENOENT, ENXIO, EACCES,
EPERM, ENODEV, or EIO return was observed during that bounded window.
That narrows the failure without establishing the native payload result
or proving that every possible dependency is available.

The receive-side control (2026-11-20) confirmed two deliveries from
the helper to `fairplayd.A2` and two in the reverse direction during
the original initializer call. All four Mach receive/copyout paths
returned 0. The unsaturated trace and public HTTPS 200 accompanied the
same original hardware-info status -42053. Classification used the
kernel-owned sender metadata and exported only direction and transport
status. These observations rule out missing delivery for the observed
exchanges. They do not disclose what FairPlay returned or which
condition caused the native hardware-information query to fail.

A further round classified only the Mach header envelope. In order, the
observed warning was preceded by a header-only request with a longer
simple reply and a complex request with a short simple reply. All four
deliveries succeeded and the original device-info status was still
-42053 with HTTP 200. The reply classes do not establish the semantics
of either reply. No payload, descriptor, port value, or token was logged.

The port can expose different virtualization values to userspace
processes. A scoped observer of the existing `kern.hv_vmm_present`
return path reproduced -42053 with HTTPS 200 and no fresh query by the
helper's request thread, fairplayd.A2, or mobilegestaltd during the
window. A standalone helper read returned 1. The negative observation
does not exclude cached state or other callers, so the experiment
does not justify changing the value returned to any application.

## Original raw Mach service declaration control

The test replaced only the signed port cache and its detached signature
with the previously built version whose FairPlay Mach service declaration
matches the original. The kernel, diagnostic helper and trust modules
remained the same. Visible cache file sizes matched the staged pair.
After HTTPS 200, all three queried original FairPlay endpoints were
registered. The original daemon initialized successfully. Both original
apps still reported Mescal session failure and media token encoding failure.
The bounded before/after IOKit snapshots matched and were not saturated.
The operating system denied the helper's optional task inspection, so the
test gives no direct evidence about which endpoint handled either request.
The tablet returned to TWRP.

## Clock and FairPlay restart control (2026-11-19)

The signed-out original boot first initialized FairPlay at calendar time zero
with selector-21 status 0. Once iPadOS had valid UTC and HTTP 200, the helper
sent SIGTERM once to the original daemon and observed a replacement PID.
The 2048-event observer was already full, so it could not qualify startup
for the replacement. The storefront test was skipped in that round. The
X910 returned to TWRP. This result does not determine whether restarting
FairPlay affects Mescal.

A separate boot seeded real UTC before the driver's first calendar query.
FairPlay returned inner selector-21 status 0 and the tablet later reached
the public bag endpoint over HTTPS. Both original app captures again
showed a failed Mescal session and media-token encoding failure. The clock
change alone did not resolve either storefront.

After the observer began keeping only IOKit results and exit markers once
selector 21 initialized successfully, the original daemon could be
qualified after one normal relaunch with valid UTC and public HTTPS.
The old and new task each returned inner selector-21 status 0. Each
before/after storefront pair contained the same 931 published events,
with no capacity or allocation failure. No additional FairPlay-daemon
IOKit method return was observed during either storefront request.

App Store still reported Mescal session failure and no token signature.
Music reported `AMSFairPlayGetHardwareInfo` status **-42184** in this round
and media-token encoding failure. The original AMS wrapper forwarded the
numeric result from its native device-information routine. The result
does not define which verification or dependency failed inside that
routine. Native account use remains unqualified. The tablet returned
to TWRP.

## AES source 2204 completed, native Mescal still failed (2026-11-19)

The late provider observer identified one previously unclassified decrypt
request as source 2204. The original firmware lists it under UID root
2000. The signed-out diagnostic provider derives 2204 using the existing
local root and the fixed firmware context. The candidate validated all
181 vtable slots and passed the host derivation and storage tests.

On X910 the provider completed two 2204 requests by the first public HTTPS
200 and before the helper started the bag probe or opened either app. No
new source refusal appeared while launching App Store and Music. The
original native bag was loaded and unexpired. Both original apps still
reported Mescal session failure, no signature, and media-token encoding
failure while the public network path was usable.

This rules out the refused 2204 operation as the sole cause of the
storefront failures. A separate signed-out probe through the original
`AMSMediaTokenService` subprofile also resolved the signing certificate URL
with no error. The bag was loaded and unexpired. The probe did not retrieve
or output the URL, certificate contents, or any account values.

The remaining observed blocker is the native Mescal signing session.
Its underlying failure and a compatible genuine signer have not been
established. These tests do not qualify real account access.

## LaunchServices finishes seeding and Music opens (2026-11-19)

A signed-out boot after the tablet had been used for Ubuntu required restoring
the tested X910 UEFI loader in the boot partition. The previous boot image was
backed up before writing UEFI v29. The next controller verified that loader
before rebooting. The diagnostic kernel and service configuration were retained.

During startup, original `lsd` clients waited in `_LSDatabaseWaitForSeeding`.
Its workers were enumerating original system bundles and building localization
tables. Allowing initialization to finish brought up SpringBoard. No database
reset or service restart was added for this round.

Music opened in the foreground and showed “No hay conexión a internet”. The
App Store launch request was accepted, but the camera still showed Home and
storefront availability was unverified. Original FairPlay's selector-21
inner status remained 0.

A follow-up reached SpringBoard again. Network.framework reported no usable
route, no DNS, and no Wi-Fi path. The BSD IPv4 routing table still had an
`en0` default gateway and the helper responded on the LAN. The resolver
failed for the public bag hostname. Both the bag and unrelated public Apple
HTTPS control returned NSURLErrorDomain -1009 on the tablet and HTTP 200
on the Mac. The original AMS user-agent probe finished, while AMSBag
returned AMSErrorDomain 203. Separately, App Store's main thread waited in
a synchronous CoreLocation call during authorization initialization.
A subsequent round displayed the original App Store navigation and “No se puede
conectar”. On that boot, the active en0 link and local IPv4 state existed, but
configd published neither a primary IPv4 service nor usable DNS servers.
A public TCP connection using an IPv4 literal returned ENETUNREACH, and a
route lookup for that destination failed after configd relaunched. Restarting
configd once did not recover the path. The exact reason the en0 service is
not selected remains open. The native lease refresh was accepted, yet the
following sample still found no en0 IPv4 service, no global gateway, and no
DNS servers. Public TCP still returned ENETUNREACH and HTTPS still returned
NSURLErrorDomain -1009. The helper records fixed numeric statuses and presence
flags. It does not record local addresses, DHCP options, service identifiers
or network names.

## Public internet returns before a token encoding failure (2026-11-19)

A control boot used the original diagnostic ADT without a host UTC seed. The
first three network samples were offline. At roughly 190 seconds, iPadOS had
set current UTC and published the en0 default service and DNS. Name resolution
and public IPv4 TCP succeeded, and HTTPS to the original bag returned HTTP 200.
The reachable path persisted through the Music request. Earlier seeded samples
were taken before this point, so the difference does not establish that UTC
seeding caused the initial network delay.

Both original apps opened. App Store still showed “No se puede conectar”.
Music's original media-token request logged token encoding failure with
Mescal-related error metadata while the route remained up. FairPlay's original
selector-21 provider status was 0 before and after these requests. The native
user-agent probe prepared its device component. The AMSBag probe's specific
URL lookup returned 204. Public HTTPS and service signing are separate checks.

A repeat confirmed the public path and the native bag flags loaded=1 and
expired=0. Captures attached to the original App Store and Music processes
after launch and before requesting public content. Both reported Mescal
session failure, missing signature, and token request encoding failure.
One additional AES source was refused after boot. Expanded metadata
identified a decrypt request for source **2204**. Its process context was
outside the four named observer classes. The before/after service samples
establish when the refusal appeared in the boot, but do not identify the
specific caller or establish causality. No account authentication or
protected playback has been validated.

## Local FairPlay and AMS startup recovered (2026-11-14)

In signed-out hardware rounds, the explicit local software root supplies an
AES-derived key to operation 2201. The original selector-21 inner status
changed from **-42402** to **0**. The original `fairplayd.A2` stayed alive and
waited for work. It initialized on a later boot with the same local root.
The native AMS user-agent probe completed with the bag loaded and unexpired.

The catalogs remain unverified. In the last UI round, SpringBoard and
backboardd were waiting on LaunchServices while the display still showed
the Apple logo. The next distinction is between an active LaunchServices
rebuild and a stalled request. FairPlay startup success does not qualify
license validation, protected playback or sign-in on this tablet.

See [the provider and build instructions](../../diagnostics/software-aes27/README.md)
and [the IOKit observations](../../docs/notes/x910-fairplay-iokit-observed-20261113.md).

## Executed boot dependencies — absent IOAES, zero UTC (2026-11-14)

A bounded caller-filtered boot probe in the original FairPlay driver records
calendar seconds **0** and four completed **IOAESAccelerator lookups returning
no service**. The snapshot is complete and per-kind capture unsaturated. The
daemon's provider/context words are non-null before and after selector 21;
its operation status remains -42402. These findings establish executed
initialization gaps, not which one causes the status. Full-process syscall
metadata has not found a conclusive earlier error. Use28 was restored after
both rounds. Next: controlled real-UTC boot handoff, with native crypto and
service responses unchanged; IOAES compatibility remains open.

## Current measured provider status — -42402 (2026-11-14)

The original selector-21 action returns transport success but embeds its
provider's int32 status at output +0x224. A bounded, class/size-guarded four-byte
observer measured **-42402** in three daemon lifetimes before clean exit.
The meaning remains unproven. Original native app logs separately report
hardware-info failure -42023 and token encoding failure. No account login is
justified by these results. The public-model product-id experiment did not
change the provider status and was restored to use28; it is not a fix. The next
diagnostic observes process initialization and provider/context non-nullness.
See the [consolidated local observations](../../docs/notes/x910-fairplay-iokit-observed-20261113.md).

## Current local blocker — native FairPlay hardware-info request (2026-11-13)

See the [native AMS/CoreLocation follow-up](../../docs/notes/x910-fairplay-iokit-observed-20261113.md#native-ams-and-corelocation-follow-up).
The original AMSBag's wait is attributed to the unready raw FairPlay endpoint.
A scheduling-only CoreLocation configuration experiment removes AppStore's
separate main-thread startup wait. Both original apps now report native
FairPlay hardware-info status -42023 and token encoding failure; catalogs remain
unavailable. This is not evidence that account login will resolve the failure.
Completed hardware rounds restored use28; only code offsets/fixed error metadata
are collected. Next: fairplayd's selector-21 caller and exit path, preserving
original responses and authorization.

## Follow-up hardware — explicit exit immediately after selector 21 (2026-11-13)

See the [post-IOKit and AMS follow-up](../../docs/notes/x910-fairplay-iokit-observed-20261113.md).
Three additional sequential signed-out rounds used an expanded metadata-only
buffer and copied syscall/Mach/exit units. In the first two selected daemon PIDs
of each boot, successful selector 21 is followed by the carrying mach_msg2 trap
returning 0, then SYS_exit and exit1(0), on the same thread. No intervening
observed BSD/normal-Mach error explains the exit. The internal userspace decision
or driver reply/blocking contract remains unresolved. Reported output sizes
stay 4/4/552 bytes for selectors 22/23/21; no response contents were read.

The public bag GET first returned -1009 then 200. The last round waited for
HTTP 200 **before opening the apps**, and confirmed 200 again afterwards.
Music still showed Cargando…; no catalog success was established. The bounded
public OSLog collector closed with quality counters but did not reconstruct an
AMSBag request lifecycle. Generic XPC/FairPlay mentions are not failure or
causality proof. The exact AMSBag blocker is still unknown.

All three rounds independently restored use28 and verified all five hashes;
final TWRP was visually confirmed with no temporary mounts. 22 focused host
tests pass, copied ARM64e units/helper build, prelink baseline contract and loader
validation pass. No credentials or protected playback were used; no Apple binary patches or
weaker authorization/verification were introduced.

## Local hardware result — IOKit succeeds before clean FairPlay exit (2026-11-13)

See [PID-correlated IOKit hardware observation](../../docs/notes/x910-fairplay-iokit-observed-20261113.md).
The actual local XNU sources were found under UniXNU `out`; the auditor's prior
`out` exclusion caused its false negative. A minimal own-port observer was
compiled, linked, prelinked, tested offline and booted once with X910-LOCAL.
The initial unsaturated snapshot records **six successful original-daemon opens
and eighteen successful user-client method returns** (selectors 22, 23, 21 per
process). A later retained prefix contains a seventh complete sequence; **one
PID is directly matched to that successful sequence and a kernel exit status
0**. The helper control instead returns IOKit `0xe00002c2` inside newUserClient.
No argument/result payloads were recorded; successful IOReturn does not validate
payload semantics, licensing, XPC readiness or catalogs. Later snapshots filled
the bounded buffer, so missing-call conclusions are invalid.

Original Music and App Store catalogs remain blank. No credentials entered.
The round returned to TWRP; use28 was restored and all five ESP hashes were
independently verified, temporary mounts cleared, and TWRP visually confirmed.
Continue with post-IOKit initialization and independent AMSBag completion,
without assuming an IOKit open failure or a single catalog cause.

## Latest offline results — FairPlay process initialization (2026-11-13)

- [Run #43342713811](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43342713811) analyzed **672,798** original decoded OSLog events. The **39 spawn**, **41 inactive**, and **4 XPC** events bearing the `fairplayd.A2` name (84 total) carry one identical PID in the metadata and *no spawn PID in the decoded message*. All 84 have no decoded process name. Consequently the existing correlation remains **launchd-label-only, not a FairPlay daemon PID-specific lifetime reconstruction**. No private PID values were exported.
- [Run #43343241771](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43343241771) located an original Apple `fairplayd.A2` binary in the Mac project's local, private payload tree, architecture **ARM64e**, ~14.8 MB, with 11 system library imports including IOKit, AuthKit, Security, CoreTime, Foundation and ManagedConfiguration.
- [Run #43343680751](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43343680751) inspected only allowlisted native imports of that **unaltered** Apple binary. Relevant references include `IOServiceOpen`, `IOServiceMatching`, `IOServiceGetMatchingServices`, `IORegistryEntryCreateCFProperty`, `IOConnectCallStructMethod`, `xpc_connection_create_mach_service`, `xpc_connection_send_message`, `bootstrap_look_up` and `MGCopyAnswer`. The signature entitlements decode successfully (12 keys), and key names include FairPlay and IOKit categories; no entitlement values or license material were exported. Static imports show **possible call paths**, not that any given call fails during startup.
- The next focused measurement should instrument **the genuine original daemon's IOKit user-client opens and return statuses** with minimal, reversible diagnostics in our port (or decode process-owned logs sufficiently to establish those statuses). First determine whether the existing kernel-side IOKit implementation exposes a safe observation hook without altering API behavior. **Do not** fake device identity, make DRM/license requests, patch Apple binaries, leak entitlements, or enter Apple credentials.
- Current on-device safety baseline is still approved use28 (five SHA-256 values restored and independently verified in TWRP; see prior section). Catalogs remain blocked, and FairPlay service *readiness* remains unproven despite successful bootstrap Mach-name registration.

## Update 2026-11-13 — FairPlay Mach registration confirmed; service readiness still unknown

- Protected, signed-out diagnostic run [#43323548321](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43323548321): native `bootstrap_look_up` from our allowlisted helper returned `kr=0`/registered endpoint for **all four original** `fairplayd.A2` MachServices (`com.apple.fairplayd`, `.versioned`, `.xpc`, `com.apple.unfreed`) and control `com.apple.xpc.amsengagementd` both before and after the App Store open attempt. It proves bootstrap **name/port registration**, **not** that the service replies to XPC, completes FairPlay initialization or processes licenses. The `fairplayd.A2` process was **not running** at the initial `alive` query, while `amsengagementd` was. App Store open command succeeded; Music open command failed after the remote helper lost contact. No catalog success or Apple account login established.
- The original run ended in TWRP but failed the five-hash restoration gate. Subsequent read-only [#43326597049](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43326597049) isolated the **only differing ESP file** to `EFI/UniXNU/unixnu.toml`; original kernel, ADT, addon and trustcache already matched. A stale read-only TWRP ESP mount caused EBUSY during attempted menu-only recovery; [#43329156331](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43329156331) identified the mount without writes. The bounded recovery [#43329727594](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43329727594) released only the known stale mount, restored the approved menu and **verified all five use28 ESP hashes**. Later read-only TWRP/OBS preflight [#43330473290](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43330473290) passed.
- [#43341841602](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43341841602) audited the prior Mac-private host/kernel log paths offline: the host log contained `restoring use28`, `RESTORE-DONE`, `ROUND-DONE` in order, but there were no kernel panic/watchdog strings in that host log. The expected bounded kernel capture directory was not present at that path, so **no conclusion about actual kernel faults or reason for helper transport loss** is supported.
- **Next diagnosis:** determine why FairPlay's **original process** terminates cleanly within tens of milliseconds despite declared KeepAlive and registered Mach names. Distinguish process-start/internal IOKit initialization, log-decoder gaps, and independent public AMS bag/storefront loading. Avoid treating lookup registration as a working FairPlay XPC exchange or assuming it is the cause of the blank catalogs.
- The original Apple apps remain without verified public catalogs. Keep signed out; software-only Keychain cannot safely protect an Apple Account. No real credentials or license material used. Do not perform additional partition experiments unless the standard single-device preflight, exclusive runner, backups/rollback and all five post-run hashes are guaranteed.

## Latest signed-out XPC attribution (2026-11-12)

See [XPC lookup attribution note](../../docs/notes/x910-xpc-lookup-attribution-20261112.md). PRs #108, #110 and #112, run #43310621458: 734 XPC failed lookup/code 3 logs largely mention CommCenter/CoreTelephony, PowerLog and Proactive auxiliary services, **not an explicitly identified FairPlay endpoint**. The original timestamp comparison mixed 1970 startup and 2026 time; fixed using validated numeric OSLog event times. No evidence yet that generic XPC errors directly block Music/App Store. Next: non-DRM direct read-only Mach bootstrap lookup of fairplayd.A2's four registered service names. Use28 and other OS partitions unchanged; account still signed out.

## Latest 2026-11-12 update — approved use28/r106

See [native fairplayd.A2 launchd contract](../../docs/notes/x910-fairplay-launchd-contract-20261112.md). Signed-out, approved live run [#43294615917](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43294615917) verified original `com.apple.fairplayd.A2.plist`: **KeepAlive=true**, no explicit RunAtLoad, **EnableTransactions=false**, **EnablePressuredExit=false**, four MachServices; disabled label absent; FairPlayIOKit has one registered service. TWRP recovery verified. Offline run [#43296276779](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43296276779) paired 38/39 service-name spawn/inactive events (median **27.644 ms**, not PID-matched) from old native logs. Restart loop is consistent with KeepAlive, but underlying reason for clean short-lived process remains unproven. App Store and Music catalog **not fixed**. No account credentials entered. Historical r82–r85 entries below are not claims about current use28 binaries.

Progress report. Started 2026-11-10 ~18:00. Living document: newest results at the top of each section.

## 0. Ground rules applied here

- Only original Apple binaries (Music.app, akd, adid, fairplayd.A2, securityd …). No custom client, no web player, no proxy device.
- No copied identities. **The use ADT (bl13) carries the owner's real iPad Pro serial** (`serial-number` / `mlb-serial-number`,
  set 2026-11-08 for Settings > About). Every round that may reach Apple's servers uses **ADT bl13id** instead
  (`x910-payload/bl13id`, serial `X910-LOCAL`: locally generated, the hyphen guarantees it is no real Apple serial).
- No forged licenses, no subscription simulation, no TLS bypass. Credentials and 2FA only through Apple's own UI, typed by the owner.
- Diagnostics never print secrets (keychain probe stores a fixed public value; MobileGestalt identifiers reported by length only).

## 1. Installed system facts (24A446, iPad17,3 identity)

| Item | Fact |
|---|---|
| OS | iPadOS 27.0.1 24A446, system image `043-68950-668.dmg`, cryptex `043-69086-713.dmg` |
| Kernel | source-built XNU (xnu-12377 tree, UniXNU) + 31 genuine Apple kexts prelinked from the iPad17,3 kernelcache (`profiles/os/ipados-27.0.1-24A446/profile.toml` `roots`) |
| Apple security kexts in the use kernel (r82) | **none** of FairPlayIOKit, AppleSEPKeyStore, AppleSEPManager, AppleCredentialManager, AppleS8000AES (strings for them in the image are leftover bytes outside every fileset entry) |
| AppleKeyStore | UniXNU AppleKeyStoreState 42ff83e (`sheng-aks=1`): state queries only (lock state, device state, system bag 0). **Every key wrap/unwrap selector fails** → Keychain cannot store protected items |
| Music.app | not on the system volume: staged system app `/private/var/staged_system_apps/Music.app` (com.apple.Music 3.1, 4026.110.1, arm64e), exposed by `x910-apps` |
| launchd | `sheng-lite=1` wrote a disabled list into Data's `/private/var/db/com.apple.xpc.launchd/disabled.plist` (persistent, launchd format, locked UF_IMMUTABLE by helper gest27): includes **com.apple.adid**, **com.apple.fairplayd.A2**, com.apple.identityservicesd, com.apple.amsengagementd, CommCenter, bluetoothd … (`UniXNU-x910-ipados27/package/BootWatchdogPolicy.c` lite_jobs) |
| Activation | not yet inspected on the device |

## 2. Dependency map (from the 24A446 binaries)

```
Music.app (adi-client, authkit.client.private, itunesstored.private, allow-protected-content-playback, mobileactivationd.spi)
 ├─ AppleMediaServices (amsaccountsd, bag, storefront, Mescal/FairPlay signing via fairplayd)
 ├─ AuthKit → akd (anisette via adid; keystore.sik.access + security.attestation.access + mobileactivationd device-identifiers)
 │    └─ adid ──IOServiceOpen──► com_apple_driver_FairPlayIOKitUserClient   (ProvInfoIOKit: generateSeed, getEncryptedSeedSegment, exchangeWithHoover)
 ├─ accountsd / appleaccountd (account store, Keychain tokens)
 ├─ securityd (Keychain) ──► AppleKeyStore wrap/unwrap (kAppleKeyStore selectors 10/11)
 ├─ itunesstored / itunescloudd / medialibraryd / musicd (subscription, library, leases)
 ├─ fairplayd.A2 ──IOServiceOpen──► com_apple_driver_FairPlayIOKitUserClient (also AvpFairPlayUserClient on VMs)
 ├─ fairplaydeviceidentityd (keystore.fairplay, keystore.sik.access, attestation)
 └─ mediaplaybackd / audiomxd (CoreMedia playback, FairPlay Streaming key requests)
```

`com.apple.driver.FairPlayIOKit` (kernelcache prelink info): OSBundleLibraries = kpi.bsd, **kpi.dsep**, kpi.iokit, kpi.libkern, kpi.mach,
kpi.private, kpi.unsupported only — no SEP, AES engine or AppleKeyStore kext dependency; personality on IOResources
(IOResourceMatch IOKit), user client `com_apple_driver_FairPlayIOKitUserClient`.

## 3. Implementation changes

| Change | Files | Why | Backup |
|---|---|---|---|
| FairPlayIOKit added to the prelink roots | `UniXNU-ipados27/profiles/os/ipados-27.0.1-24A446/profile.toml` | Approach A: restore Apple's own kext that adid/fairplayd need | `~/x910-work/fp1-backup/profile.toml` |
| Reviewed prelink anchor `0xfffffe000ae00dd0 → _kmem_free_external` | `UniXNU-ipados27/kits/XnuPrelink/fixtures/fileset-24A446-symbols.json` | the only call FairPlayIOKit had unresolved (stubbed) | `~/x910-work/fileset-24A446-symbols.json.before-fairplay` |
| AppleKeyStoreState pinned to upstream 5454637 (software key wrap) | `UniXNU-ipados27/components.toml`, submodule `drivers/AppleKeyStoreState` | Approach C: Keychain needs wrap/unwrap | `~/x910-work/fp1-backup/components.toml`, `NativeKeyStoreEvents.cpp.42ff83e` |
| `native_aks_device_id()` (from /chosen unique-chip-id, as sheng upstream) | `UniXNU-x910-ipados27/{display,package}/KeyStoreProbe.cpp` | the wrap key source the new keystore needs | `~/x910-work/fp1-backup/*-KeyStoreProbe.cpp` |
| Helper gest30 probes (`ioclass`, `ioopen`, `kctest`, `jobs`, `disablejob`, `mg`, `https`) + keychain/MobileGestalt entitlements | `UniXNU-x910-ipados27/tools/x910-helper/` | measurable baseline from the device | `~/x910-work/x910-helper.m.before-gest30` |
| ADT bl13id (serial X910-LOCAL) | `x910-payload/bl13id/` | never present the owner's real iPad identity to Apple | — (new file) |

Security limitation of the software keystore: the wrap key is SHA-256("UniXNU AppleKeyStore v1" ‖ unique-chip-id). The ADT seed is not
secret and lives on the ESP, so anyone with the storage can decrypt the Keychain. No passcode, no class separation, no hardware binding.

## 4. Test results

All on the real SM-X910. Rounds boot the use26 args (menu v180) with the test kernel, ADT bl13id and a test addon, then
`restore-use2.sh` puts use26 back (verified RESTORE-DONE after each).

### fp1 (window184, 18:34) — kernel r83 = r82 + FairPlayIOKit, stub keystore
- Boot normal to the lock screen; Music.app, Settings open. **FairPlayIOKit loads**: `ioclass com_apple_driver_FairPlayIOKit` → 1
  service, `IOUserClientClass = com_apple_driver_FairPlayIOKitUserClient`. Opening it from the (unentitled) helper → `0xe00002c2`.
- **Keychain broken**: `SecItemAdd` → **-25291 errSecNotAvailable** for every class (ak, aku, ck, cku, akpu).
- Running: securityd, keybagd, akd, accountsd, amsaccountsd, appleaccountd, fairplaydeviceidentityd, mobileactivationd, apsd, cloudd,
  nsurlsessiond, trustd, itunesstored, appstored, storekitd, itunescloudd, medialibraryd, mediaremoted, mediaplaybackd, audiomxd.
  Not running: adid, fairplayd.A2 (disabled by sheng-lite), identityservicesd (disabled), musicd (on demand).
- MobileGestalt: ProductType iPad17,3, DeviceClassNumber 3, BuildVersion 24A446, RegionInfo TY/A, serial length 10 (X910-LOCAL),
  UDID length 40, ShouldHactivate 0. ADT /chosen carries the "Hactivation" tuple (certificate-production-status 0,
  effective-production-status-ap 0, certificate-security-mode 1, effective-security-mode-sep 1) = local activation by development fusing.
- Kernel log: Music.app opens TCP/QUIC connections to Apple (17.253.65.x:443); itunesstored sandbox denial `mach-lookup com.apple.fairplayd`
  (service not registered while fairplayd is disabled).
- `enablejob com.apple.adid`, `enablejob com.apple.fairplayd.A2` (Data's launchd disabled.plist, 30 → 28 entries).

### fp2 (window185, 18:47) — kernel r84 = r83 + AppleKeyStoreState 5454637 (software key wrap)
- **Keychain works**: add + read back match for ak, aku, ck, cku and **akpu** (passcode class AuthKit uses for GrandSlam tokens).
- **Public AMS bag reachable natively**: anonymous GET `https://bag.itunes.apple.com/bag.xml` → HTTP 200, 56 554 bytes,
  `x-set-apple-store-front: 143454-2,8` (Spain). TLS/trustd fine. (At ~160 s the same request said -1009 offline: Wi-Fi not up yet.)
- **fairplayd.A2 still exits at once** with the kext present: launched at 172.9 s, 182.1 s, 193.0 s, 203.1 s … (launchd KeepAlive
  respawn every ~10 s), no crash report. Same symptom HakiOS saw on iOS 16 (they found it exits before touching IOKit).
- adid is on demand (RunAtLoad false): not started because nothing asked for anisette yet.
- Unified log (Data copy `stores/data27-fp2.img`, logarchive from db/diagnostics): **Music's AMS bag requests never leave the device**.
  `AMSBagNetworkTask [A476D151]` (profile Music) and `[C321D577]` (AMSCore) log "Encoding request for URL: https://bag.itunes.apple.com/bag.xml"
  then nothing for 50 s (no Finished/Failed). Music connects to `com.apple.fairplayd.xpc` meanwhile. Same stall HakiOS found
  (AMS waits for FairPlay's device type from fairplayd). Music runs signed out: `ICMusicSubscriptionStatus statusType:Disabled`
  (expected without an account); a placeholder iTunes account `username = local` exists.
- fairplayd.A2 log: only `container_system_path_for_identifier: success`, then launchd "service inactive" 10 ms later.

### fp3 (window186, 19:22) — kernel r85 = r84 + hv_vmm_present 0 for fairplayd.A2/adid/fairplaydeviceidentityd + exit trace
- **Keychain persists across a reboot**: the five items written in fp2 read back (match) at the start of fp3.
- **Native anisette works**: helper `anisette` (AKAnisetteProvisioningController anisetteDataWithCompletion: → akd → adid →
  FairPlayIOKit) → `AKAnisetteData`, MID length 80, OTP length 40, routing info set, **no error**. This is the step HakiOS failed
  (adid -42410 → server "MID is invalid" -80009). Identity presented: X910-LOCAL serial, locally seeded ECID.
- **fairplayd.A2 exits with status 0** (`sheng-exit: fairplayd.A2[463] status 0x0 reason ns 0 code 0x0`) ~30 ms after each spawn,
  also with hv_vmm_present = 0 for it → the VM flag is not the cause (the vmm change stays harmless; kept for now).
- Public bag still HTTP 200 from the helper; Music still runs signed out.

### fp4/fp5 (windows 187/188, kernels r86/r87)
- A kernel-log trace of fairplayd.A2's syscalls produced no usable lines (message-buffer ring overwritten). **Stopped there on
  purpose:** instrumenting the obfuscated FairPlay daemon to find and get past the check that makes it exit would be working
  around a DRM protection mechanism. The tracer patch was removed from the series
  (kept only as `~/x910-work/fp1-backup/fptrace.patch.retired`); r86/r87 are not to be used.

## 5. Status and blockers

| Milestone | State | Evidence |
|---|---|---|
| A. Music.app starts | **done** | opens, frameworks/daemons up, subscription monitor runs (signed out) |
| Keychain (software keystore) | **done** (r84+) | all classes incl. akpu, persists across reboot (fp2→fp3) |
| Native anisette (akd→adid→FairPlayIOKit) | **done** (r83+) | fp3/fp4: MID 80 / OTP 40, no error |
| B. Public catalog | **blocked** | AMS bag requests of Music never sent: they wait for fairplayd.A2, which exits(0) ~30 ms after every launch |
| C. Apple Account sign-in | not tried | needs the owner at the tablet; prerequisites (keychain, anisette, network) now present |
| D–F. Subscription, library, licensed playback | blocked by B / FairPlay | every media daemon (mediaplaybackd, audiomxd, itunescloudd, itunesstored, amsaccountsd) is a FairPlay client |

Main blocker: **fairplayd.A2 exits cleanly at start**, so AppleMediaServices never gets its FairPlay device data and Music cannot
reach the catalog; licensed playback also depends on it. Finding out why would mean reverse-engineering the daemon's obfuscated
protection logic, which this work does not do. What remains possible without that: the owner's own sign-in test through Settings
(native AuthKit), and observing only documented, non-DRM behaviour.

Other notes:
- Data's launchd disabled.plist now has adid and fairplayd.A2 **enabled** (fp1). On the use kernel (r82, no FairPlayIOKit)
  fairplayd.A2 is respawned every ~10 s; `disablejob com.apple.fairplayd.A2` (helper gest30+) puts it back.
- r85's vmm change (hv_vmm_present 0 for FairPlay daemons) did not change fairplayd's exit; it can be reverted
  (`~/x910-work/fp1-backup/zzzzzzzzzzzzzzzz-x910-vmm-user.patch`).
- The use state is still use26 (kernel r82): it has neither FairPlayIOKit nor the software keystore.

## 6. Next action

Owner decision: whether to try a native Apple Account sign-in in Settings on a test boot (r85 kernel, ADT bl13id with the
local serial). That tests milestone C only; it does not unblock Music's catalog or playback.
