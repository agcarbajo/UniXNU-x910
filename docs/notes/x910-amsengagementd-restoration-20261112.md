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
