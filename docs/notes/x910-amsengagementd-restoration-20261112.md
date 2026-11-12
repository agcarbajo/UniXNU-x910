# AppleMediaServicesUI / amsengagementd — original launchd service restored (2026-11-12)

## Confirmed baseline

- Original Apple service executable exists in the running iPadOS image at `/System/Library/PrivateFrameworks/AppleMediaServicesUI.framework/amsengagementd`.
- Original `/System/Library/LaunchDaemons/com.apple.amsengagementd.plist` exists and declares MachService `com.apple.xpc.amsengagementd`.
- `com.apple.amsengagementd` was present as **disabled** in iPadOS Data's `/private/var/db/com.apple.xpc.launchd/disabled.plist`, consistent with the previously documented sheng-lite policy.
- The original process was absent in repeated read-only checks before and after opening the native App Store and Music.
- App Store had previously logged an XPC lookup failure for `com.apple.xpc.amsengagementd`. The service's disabled status offers a direct explanation for that lookup failure, **not by itself proof that enabling it fixes the storefront**.

Evidence: [local Mac audit](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43278760147), [real iPadOS executable/plist/liveness](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43279562338), [persistent disabled status](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43280649191).

## Corrective operation

[PR #71](https://github.com/agcarbajo/UniXNU-x910/pull/71) restores the **original** service, without replacing or modifying any Apple executable. It uses existing helper commands and safeguards:

1. Verify a single TWRP recovery device, approved use28, five local/ESP matching hashes, sufficient charge and no competing X910 round.
2. Re-confirm the original launchd binary/plist/MachService and the exact disabled flag.
3. Copy the entire existing `disabled.plist` to a private, owner-local backup directory on the Mac and validate its plist format, disabled flag and SHA-256.
4. Invoke `enablejob com.apple.amsengagementd` on the existing authenticated helper to remove only this one disabled entry.
5. Re-read the disabled list, request a one-label rollback if the postcondition fails, and return to TWRP for independent ADB verification.

Result: [corrective run #43281763734](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43281763734), [Issue #72](https://github.com/agcarbajo/UniXNU-x910/issues/72):

- `ENABLED_PENDING_NEXT_BOOT`; before `disabled`, after `not_in_disabled_list`.
- Private backup created and verified.
- Original service checked before enabling; exactly one disabled-label entry modified.
- Returned to TWRP, independently verified.
- No changes to ESP, Android, Ubuntu, GPT, Apple system executables, certificates, licenses or Apple Account credentials.

**Important:** the stored launchd-disabled list is persistent and the change becomes active on the *next boot*. Restore is available through the existing helper's `disablejob com.apple.amsengagementd`, using the private backup for forensic comparison. A new run of the native UI is needed to prove the service launches and whether StoreKit/AppleMediaServices can show the catalog.

## Post-fix validation

The next read-only boot, [Issue #73](https://github.com/agcarbajo/UniXNU-x910/issues/73), uses `scripts/x910_amsengagementd_live.py` to check:

- Persistent label is absent from the disabled list after the reboot.
- Original `amsengagementd` process liveness before apps, after App Store and after Music.
- Real photographs via OBS of signed-out native App Store and Music; process presence/open-command responses alone are not evidence that catalog content loads.
- Recovery to TWRP without extra writes.

The original, unmodified AppleKeyStore software-key warning remains: do **not** enter a real Apple Account password until the security risk of a publicly derivable wrapping key has been addressed. FairPlayIOKit registration and valid test Keychain reads are not evidence of FairPlay DRM/licensing correctness.


## Native post-fix storefront and FairPlay observations — 2026-11-12

**Restoring Apple's original amsengagementd removes an XPC registration blocker, but does NOT load the public storefronts.**

- [#43282956277](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43282956277): after boot the genuine amsengagementd runs at three checkpoints and is no longer launchd-disabled; TWRP verified. Photos were Lock Screen/Home because LaunchServices open-app was not foregrounding apps; fixed with FrontBoard in [PR #76](https://github.com/agcarbajo/UniXNU-x910/pull/76).
- [#43284459314](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43284459314): actual FrontBoard OBS photographs show **App Store still entirely white** and **Music sidebar visible with an empty catalog**. Same observed UI as pre-repair #43240883430. Return to TWRP verified.
- [#43286249903](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43286249903): 8 new tracev3 files (~21.4 MB) and timesync downloaded read-only to a private Mac archive, return to TWRP verified. FrontBoard log trigger fixed in [PR #77](https://github.com/agcarbajo/UniXNU-x910/pull/77).
- [PR #79](https://github.com/agcarbajo/UniXNU-x910/pull/79) validates and reuses original SHA256-verified UUIDText + real DSC from the same approved use28; [PR #81](https://github.com/agcarbajo/UniXNU-x910/pull/81) corrects progress tracking across different OSLog archives.
- [#43288000047](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43288000047): 822 Apple-related log events, 405 decoded and 417 decoder placeholders, 0 categorized runtime errors. The previous corpus had 752 related, 370 decoded, 382 placeholders, 2 error-like (one undecoded backtrace). The missing com.apple.xpc.amsengagementd XPC lookup was **not repeated in this sample**; absence is not proof of full AMS functionality.
- [#43288764701](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43288764701): 740 service-related events, 366 decoded, 374 placeholders. No reliable AMSBagNetworkTask start/finish lines recovered, so request completion cannot be inferred. Native launchd events show fairplayd.A2 **spawns then cleanly exits with code 0 after 41 ms**, becomes inactive. Some medialibraryd SIGKILL/shutdown events also occur, with no proven causal role.

### Remaining actions

Investigate original launchd/IOKit and public AppleMediaServices request lifecycle using non-invasive supported diagnostics or improved offline unified-log decoding; never patch DRM internals, forge licenses/device attestation or weaken signing. Do not use real Apple ID credentials until the software-only Keychain risk is resolved. Every new live round requires approved use28 hashes, exclusive TWRP, battery/backup/rollback gate and verified return. Hourly ChatGPT continuation and the 15-minute offline GitHub workflow stay enabled.
