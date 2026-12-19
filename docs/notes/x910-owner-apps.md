# x910-owner-apps

> How extra apps (TrollStore, iPadn) are installed on the X910 iPadOS 27 port, and why TrollStore's own installs cannot run yet

## YouTube crash comparison (2026-12-12)

The three archived reports from 12 November cover two distinct incidents
on 24A446. In the first, dyld reported that it could not load
CydiaSubstrate. The other 23 app-local images matched the local staging
bundle by Mach-O UUID. The later two files share one incident identifier.
All 24 app-local UUIDs matched in that incident, including CydiaSubstrate.
The termination was `EXC_GUARD`, subtype `GUARD_TYPE_MACH_PORT`, violation
`SET_EXCEPTION_BEHAVIOR`. The caller immediately above
`task_set_exception_ports` was in the YouTube image. Among the 24 local
images only the main executable directly imports this function. That
does not identify the source library linked into the executable.

[Apple documents the violation](https://developer.apple.com/documentation/xcode/conforming-to-mach-ipc-security-restrictions)
as a rejected exception behavior. Leave the kernel protection intact.
This identifies one historical launch failure in the modified 19.49.7
package. No December incident has been matched. The signed-out catalog
add-on has no YouTube entry. Neither volatile trial accessed the installed
user copy. A fresh report matching a new launch or a comparison with an
original, legitimately installed build is still needed.

## YouTube launch retest (2026-12-10)

On the installed 24A446 catalog-test set, FrontBoard accepted repeated
`com.google.ios.youtube` launches, then the YouTube process was absent at
the two- and three-second checks. The attempt was made after HTTPS had
recovered. The latest readable YouTube crash report was from November 12
and showed `EXC_GUARD` in `task_set_exception_ports`. An earlier report from
that date showed a DYLD missing-library failure. Today's launch exit has
no matching crash report in the captured set. Its cause and any relation
to the native Apple catalogs are unconfirmed.

The on-device bundle reports YouTube 19.49.7 with 20 standalone dynamic
libraries, including uYouEnhanced, uYou, iSponsorBlock and libFLEX. The
local staging bundle has the same version and library markers. Its load
commands resolve the app-local libraries. Alderis also imports Swift
runtime libraries through `/usr/lib/swift`. A launch test with a stock
build would isolate the custom package from the port's launch path.

The helper's bounded `appcrash YouTube` command now accepts the app and
preserves the `GUARD` termination namespace in summaries. The arm64e helper
built, signed and passed the host loader simulation. Hardware validation is
pending. Use a short live
stream for the next launch, since the archive query can hang the helper.

2026-11-11: the owner asked for TrollStore and iPadn (github.com/mengangs/ipadn v1.9.2 unsigned IPA) to be installed.

- **How an app is installed here**: put `NAME.app` in the addon's `apps` pair dir (now `x910-payload/apps3-stage` = GeometryJump + iPadn + TrollStore), ad hoc signed with entitlements (every Mach-O of the addon joins the owner trust cache; AMFI is real and only trust-cached binaries run). The helper's `syncOwnerApps()` (apps53-user+, runs at start; command `syncapps`) copies every app other than Geometry Dash from `/private/var/ngpu/apps` to `/private/var/ngpu/apps4` (the kernel's union over /Applications; the kernel itself only copies GeometryJump.app) and registers `/Applications/NAME.app` with LaunchServices. Verified round apps5a: both open (`open-fbs app.local.iPadn`, `com.opa334.TrollStore`).
- Signing: iPadn with `~/x910-work/apps-dl/ipadn-ent.plist` (application-identifier X910LOCAL1.app.local.iPadn; appex id app.local.iPadn.LiveActivity). TrollStore's three binaries carry signatures the codesign tool cannot parse: strip with `~/x910-work/apps-dl/strip_sig.py FILE`, then `codesign -f -s - -i ID --entitlements <their own extracted entitlements>`.
- **TrollStore's own installs will not launch yet**: it fake-signs apps for a CoreTrust bug that iOS 27 does not have, and their cdhashes are not in the trust cache. Needed: a kernel policy accepting user-installed app binaries (owner's device, owner's kernel). Not done.
- use28 addon is now `iris10a` (addon ~250 MB with the two apps).

Related: [x910-menu-default-rule](x910-menu-default-rule.md), [x910-use21-apps4-quiet](x910-use21-apps4-quiet.md).

2026-11-11 night (rounds ipadn1-6, test addon iris11a = iris10a + helper `bgdl URL [s] [default]`):
- iPadn downloads WORK: background NSURLSession (nsurlsessiond) verified for the helper (10/100 MB) and for iPadn (Tailscale, Bloons, LinkedIn, ChatGPT 270 MB, tmp file in the container's Library/Caches/com.apple.nsurlsessiond grows). The owner's first two attempts (same boot the app was first registered in) stayed at 0 bytes; not reproduced in 5 later boots. My guess (unverified): first-boot-after-registration state. Background transfers started at boot only begin once the wall clock is set (~165 s uptime).
- iPadn "Instalar" (one-tap, itms-services via its local server) stays at "Abriendo el instalador…": no system prompt. Not pursued: App Store IPAs are FairPlay-encrypted and cannot run here anyway ([x910-apple-services](x910-apple-services.md)).
- iPadn UI tap map (normalized, tap y ≈ real y + ~0.05 near the top): Descargar 0.08 0.205, Compras 0.08 0.25, Cuenta 0.08 0.30. Interactive rounds: `rounds/window204.sh` (live queue file rounds/live-LBL.q). Use recipe script: `rounds/make-use-addon.sh NAME USERDIR`.

2026-11-12 (rounds ipadn7-13, test addon iris12a = use recipe + apps55-user helper):
- iPadn one-tap install: `itms-services` is claimed by com.apple.ios.StoreKitUIService (helper `urlapps URL`), which launches and sends the request to itunesstored (SSXPCServer "Received connection"); itunesstored then logs nothing, iPadn's local listener (127.0.0.1:port) gets no connection, and StoreKitUIService gives up after 20 s ("Closing background task early"). No prompt. Next step would be finding what itunesstored waits on (bag load / SAP signing needs fairplayd, which exits here). Even if installed, App Store binaries are FairPlay-encrypted and would not run.
- Helper log reader FIXED for 24A446 (`oslog`/`oslogbg S names 0x180 MAX`): the stream entry is packed (path pointer at +28, message at +52, format/buffer/subsystem/category at +88/+96/+128/+136 of the message). oslogbg lines only go to /private/var/mobile/Library/Logs/x910-helper.out (cat it afterwards). `logstore` (OSLogStore) hangs: do not use.
- Mac disk fills with rounds: each round leaves x910-payload/<label>k (424 MB); delete them (round refuses below 3 GB free).
- ipadn14 (2026-11-12): the itms-services stall IS the fairplayd blocker of [x910-apple-services](x910-apple-services.md): after itunesstored receives the request, fairplayd.A2 is launched and exits every 10 s (pids change), itunesstored waits. Stopped there (do not reverse FairPlay). Owner was told; decrypted IPAs via the addon route remain the way to add apps.
- 2026-11-12 verified: iPadn's downloaded Tailscale IPA has LC_ENCRYPTION_INFO_64 cryptid 1 (app and 5 extensions) + SC_Info sinf: App Store packages cannot run here (no FairPlay); not installed.
