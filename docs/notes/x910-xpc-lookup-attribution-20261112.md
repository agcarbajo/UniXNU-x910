# X910 FairPlay / XPC diagnostic update — 12 November 2026

## Verified, separate from DRM hypotheses

- [PR #108](https://github.com/agcarbajo/UniXNU-x910/pull/108) / [run #43309627834](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43309627834) classified 734 post-fix messages matching XPC failed lookup / code 3; none explicitly named the four known fairplayd.A2 Mach endpoints. Those messages could not be assigned to a specific originating process via parsed OSLog.
- [PR #110](https://github.com/agcarbajo/UniXNU-x910/pull/110) and [PR #112](https://github.com/agcarbajo/UniXNU-x910/pull/112) add careful target/source checks and fix the **1970-versus-2026 clock-domain mix** that invalidated the first rate calculation.
- [Run #43310621458](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43310621458): of 734 matching XPC messages, frequent *literal service strings* were `com.apple.commcenter.coretelephony.xpc` (296), `com.apple.commcenter.xpc` (291), `com.apple.powerlog.plxpclogger.xpc` (69), `com.apple.proactive.infosuggestion.xpc` (52). These are not FairPlay targets; the remaining literal names likewise did not explicitly identify `com.apple.fairplayd`, `com.apple.fairplayd.versioned`, `com.apple.fairplayd.xpc` or `com.apple.unfreed`.
- Decoded XPC events remain without reliable `process` and Apple `subsystem` labels. Co-occurrence with launchd spawning FairPlay is **not evidence that FairPlay caused or received those failed lookups**.
- Numeric event times (when available) now provide a consistent post-sync timeline. Within the observed spawn span there were 126 XPC error-3 messages, 25 inside ±500ms windows around FairPlay launch events and 101 outside; rate comparison is sensitive to sampling/selection, so it is **not a causal diagnostic**.
- The original `com.apple.fairplayd.A2` remains `KeepAlive=true`, not persistently disabled, with IOKit registration; clean fast exit still unresolved. The public Music and App Store catalogs still do not load. No real Apple Account login has been attempted.

## Recommended next measurement

Instead of acting on generic XPC errors, perform an **explicit, signed-out, read-only Mach bootstrap lookup** of the four FairPlay declared service names plus a known-active Apple service control. Measure pre/post Music/App Store and distinguish `bootstrap_look_up` availability/permission from daemon process persistence. This should not attempt a FairPlay session, key exchange, license validation, jailbreak bypass, identity spoofing, or credential entry.

Build and validate any helper improvement offline first. A controlled device round must retain approved use28 ESP hashes, exclusive TWRP access, backups/rollback, and a verified return to recovery. The existing software-only Keychain remains unsuitable for real Apple ID credentials.
