# Native fairplayd.A2 launchd contract — X910 2026-11-12

## Device-confirmed observations

- [PR #90](https://github.com/agcarbajo/UniXNU-x910/pull/90), [Issue #91](https://github.com/agcarbajo/UniXNU-x910/issues/91) and [run #43294615917](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43294615917): owner-authorized, signed-out, read-only boot of **approved use28 / r106**.
- Original file read in the running iPadOS install: `/System/Library/LaunchDaemons/com.apple.fairplayd.A2.plist`.
- `Label=com.apple.fairplayd.A2`; `KeepAlive=true`; no explicit `RunAtLoad`; `EnableTransactions=false`; `EnablePressuredExit=false`.
- Four declared MachServices: `com.apple.fairplayd`, `com.apple.fairplayd.versioned`, `com.apple.fairplayd.xpc`, `com.apple.unfreed`.
- Persistent launchd-disabled list **does not** contain `com.apple.fairplayd.A2`. Exactly one `com_apple_driver_FairPlayIOKit` service found in the live IOKit registry.
- The original `com.apple.fairplaydeviceidentityd.plist` was also readable and declares `EnableTransactions=true` and `EnablePressuredExit=true`, unlike `fairplayd.A2`.
- FrontBoard accepted App Store and Music opens. This does **not** establish catalog rendering. Original executables and accounts were not modified; no credentials were entered. **Return to TWRP verified.**

## Offline lifecycle correlation

- [PR #92](https://github.com/agcarbajo/UniXNU-x910/pull/92) added a bounded chronological correlator. [PR #94](https://github.com/agcarbajo/UniXNU-x910/pull/94) fixed timestamp extraction using the native decoder's numeric `time` field.
- [Issue #95](https://github.com/agcarbajo/UniXNU-x910/issues/95) / [run #43296276779](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43296276779): 672,798 parsed events, 39 classified service-label spawns, 41 inactivity events, 4 XPC mentions. 38 launch/inactivity pairs within 1.5 seconds; median 27.644 ms, range 0.205–83.729 ms. Median spawn-to-spawn 5.356 seconds across 35 qualifying pairs. A prior native launchd event explicitly recorded a clean exit code 0 after 41 ms ([PR #85](https://github.com/agcarbajo/UniXNU-x910/pull/85)).
- **Caveat:** these are correlations by service label, **not PID-matched** process lifetimes or proof that every match is a genuine process exit. Duplicate spawn-related events and decoder gaps can distort cadence.

## Interpretation / next experiments

`KeepAlive=true` means launchd will keep restarting the job when it terminates; short restarts can be throttled. Consequently the observed repeated respawn is expected **after** the executable exits, but the rapid **self-termination** is not explained by idle-on-demand unloading. `EnablePressuredExit=false` makes pressured reclamation an unlikely explanation for this daemon's short lifetime.

Still unknown: whether the Apple process terminates before hardware/client initialization, whether its original XPC Mach endpoints become usable, whether an operating-system or hardware capability is absent, and whether AppleMediaServices' public bag/network lifecycle is separately blocked.

Do not patch obfuscated FairPlay internals, fake Apple device attestation, bypass licensing or weaken signatures. Continue with bounded launchd/XPC observations and original OSLog decoding. Software-wrapped Keychain is insecure for a real Apple Account; do not enter personal Apple credentials. No Android, Ubuntu, GPT, or iPadOS partitions were written during these probes.

## Additional offline decoder qualification (same 2026-11-12 post-fix capture)

- [PR #98](https://github.com/agcarbajo/UniXNU-x910/pull/98) made UUID prioritization select the existing post-UUIDText JSONL instead of incorrectly declaring `NO_LOCAL_JSONL`. [Run #43297256707](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43297256707) then inspected 110,336 in-window events.
- [Run #43297448649](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43297448649) found 14,660 missing UUIDText references across the decoded archive and 797 unknown shared strings in Apple-related subsystems; these are **decoding gaps**, not runtime failures.
- A strictly read-only original-metadata extraction [run #43297645297](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43297645297) targeted 18 UUIDText entries and copied or reused all 18; the one real DSC candidate exceeded that workflow's size cap and was skipped. Recovery to TWRP independently verified. Original approved DSC is available through the previously verified archive-reuse path.
- [Run #43298853563](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43298853563) successfully re-decoded with **31 SHA-verified UUIDText files** (previously 29), one DSC. Apple-related events still 822: 405 decoded, 417 decoder placeholders, 0 confirmed error-category events. Newly available metadata did not improve these counted messages.
- [PR #103](https://github.com/agcarbajo/UniXNU-x910/pull/103) attempted the host's native macOS `log show` against the existing private logarchive. [Run #43299620535](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43299620535) exited **65**, `NATIVE_DECODER_REJECTED_ARCHIVE`, with no decoded output; it does not independently validate the application/service state. Raw stdout and stderr were not exported.

**Practical consequence:** no newly decoded AppleMediaServices request failure has been proven; do not infer that zero categorized errors means successful bag/network responses. Focus future work on read-only launchd/XPC lifecycle observability, verified platform dependencies, and securely attributable service errors. A synthetic software Keychain remains unsafe for real Apple Account credentials.
