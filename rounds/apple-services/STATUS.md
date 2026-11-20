# Native Apple services on iPadOS 27 (X910) — Apple Music first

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
despite the signature-absence messages. A matched X910 round will use
those same two catalog items. Prior X910 App Store rounds used Numbers.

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
