# x910-apple-services

> 2026-11-10 Apple Music/Apple services work on X910 iPadOS 27 - what works (FairPlayIOKit kext, software keychain, anisette), the fairplayd blocker, and the line not to cross

Report: `x910-payload/rounds/apple-services/STATUS.md`. Rounds fp1-fp5 = window184-188.

- Genuine Apple `com.apple.driver.FairPlayIOKit` links into our kernel via the prelink roots (profile.toml) + reviewed anchor kmem_free_external (fixture fileset-24A446-symbols.json). r83+.
- AppleKeyStoreState 5454637 (software key wrap) applied as a dirty working-tree file in the submodule (the build resets clean submodules to the gitlink). Keychain works and persists. r84+.
- Native anisette works (AKAnisetteProvisioningController via helper gest31 `anisette`).
- **The use ADT bl13 carries the owner's real iPad serial**; Apple-facing tests use ADT `x910-payload/bl13id` (serial X910-LOCAL).
- Blocker: fairplayd.A2 exits(0) ~30 ms after launch; AMS bag requests in Music wait on it forever. **Do not trace/reverse fairplayd or other FairPlay internals to make it run** (DRM protection; stopped and patch retired on 2026-11-10).
- Data's launchd disabled.plist: adid + fairplayd.A2 left enabled by fp1 (fairplayd respawns every 10 s on use26); helper `disablejob` reverts.

Related: [x910-menu-default-rule](x910-menu-default-rule.md), [x910-own18-findings](x910-own18-findings.md).
