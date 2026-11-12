# x910-owner-apps

> How extra apps (TrollStore, iPadn) are installed on the X910 iPadOS 27 port, and why TrollStore's own installs cannot run yet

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
