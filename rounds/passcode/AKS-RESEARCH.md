# AppleKeyStore passcode interface on iPadOS 27 (24A446) — research for the owned kernel service

Status: static analysis only (no device run). Date 2026-11-11.

Sources disassembled (all from this OS build):

| Short name | Binary |
|---|---|
| libaks | `/System/Library/PrivateFrameworks/AppleKeyStore.framework/AppleKeyStore` (dyld shared cache; libaks is NOT in libsystem on this build, it is this framework and it keeps full local symbols) |
| MKB | `/System/Library/PrivateFrameworks/MobileKeyBag.framework/MobileKeyBag` (dyld shared cache) |
| keybagd | `/private/tmp/x/osm/usr/libexec/keybagd` (stripped; function names recovered from its own log strings) |
| SBF | `SpringBoardFoundation.framework` (`SBFMobileKeyBag*`) |
| MC | `ManagedConfiguration.framework` (`MCPasscodeManager`, `MCProfileConnection(Passcode)`) |
| stock KC | `UniXNU-ipados27/out/ipsw/24A446/kernelcache.decompressed` (strings only) |

Tag meaning: **VERIFIED (how)** = read in the disassembly of this build; **RECALLED** = from memory, not checked here;
**INFERRED** = deduced from verified facts, stated reasoning.

Tooling kept in `~/x910-work/aks-research/` (about 11 MB): `dsc.py` (shared-cache + on-disk Mach-O annotated disassembler with
local symbols from the `.symbols` file, outlined-function inlining, stub/selector/CFString resolution), listings
`aks.dis`, `mkb.dis`, `keybagd.dis`, `sbf.dis`, `mc.dis`, `mcacm.dis` (ACMLib inside MC), selector table `aks.seltab`; helpers `brief.py`, `calls.sh`, `findpost.py`.

---

## 0. Transport facts every selector shares

* **Connection** — VERIFIED (`__copy_aks_client_connection`, `___get_aks_client_connection_block_invoke`):
  `IORegistryEntryFromPath("IOService:/IOResources/AppleKeyStore")` then `IOServiceOpen(entry, task, type 0)`; fallback
  `IOServiceGetMatchingService(IOServiceMatching("AppleKeyStore"))`. Right after the open it calls **selector 0** with no
  inputs/outputs; a failure closes the connection ("failed to open userclient via %s").
* Every call is `IOConnectCallMethod(conn, selector, scalarIn, nIn, structIn, structInSize, scalarOut, &nOut, structOut, &structOutSize)`.
* **Secrets are passed as user-space pointers inside scalars** (pointer + length pair), not as struct input — VERIFIED for
  selectors 2, 5, 9, 12, 15, 30, 42, 105. The kernel side must `copyin()` from the calling task. Lengths are sign-extended
  32-bit ints.
* Handles are sign-extended 32-bit (`sxtw`). Device handle used by MKB for a single-user iPad is **0**
  (VERIFIED `_handleToUse` / `___handleToUse_block_invoke`: 0 unless the host multi-user config has bit 31 set, then -3 / session).
* libaks' own generic failure is `0xe00002bc` (kIOReturnError), `+6 = 0xe00002c2` for bad arguments.

---

## 1. libaks function -> selector -> layout

All rows VERIFIED by reading the named libaks function in `aks.dis` (the `mov w1,#sel`, the scalar array stores and the
`w3` count before `_IOConnectCallMethod`).

### 1.1 State

| libaks function | Sel | Scalars in | Struct in | Scalars out | Struct out |
|---|---|---|---|---|---|
| `aks_get_lock_state(handle, uint32 *state)` | **7** | 1: handle | – | 1: keybag state flags (see 2.1) | – |
| `aks_get_device_state(handle, out)` | **17** (0x11) | 1: handle | – | 0 | DER, buffer 0x1000 |
| `aks_get_extended_device_state(handle, out)` | **35** (0x23) | 1: handle | – | 0 | DER, buffer 0x1000 |
| `aks_get_system(handle, uint32 *out)` | **14** | `handle != 0 ? 1 : 0` scalars: handle | – | 1: system handle | – |
| `aks_generation(handle, op, uint32 *out)` | **40** | 2: handle, op | – | 1 | – |
| `aks_get_configuration(handle, CFDict *out)` | **31** | 1: handle | – | 0 | DER dict, buffer 0x8000 |
| `aks_set_configuration(handle, CFDict, passcode, len)` (`_with_acm`, `_with_opts`) | **30** | 3: handle, **user ptr to DER dict**, DER length | – | 0 | – |
| `aks_get_bag_uuid` | 23 | 1: handle | – | – | 16 bytes |
| `aks_memento_get_state(handle, out)` | 139 | (not needed: may fail) | | | |

`aks_get_system` note: with handle 0 it sends **zero** input scalars. The existing kernel code already tolerates that.

#### Device state DER (selectors 17 and 35) — VERIFIED (`__get_device_state`, `_decode_extended_state`, key table `_der_key_*`)

Both selectors go through the same `__get_device_state`; the reply is a DER `SET { SEQUENCE { UTF8String key, value } }`
looked up by key (`_der_dict_iterate` + `_dict_find_params_cb`), decoded into a 0x54-byte struct of which the **first 0x42
bytes** are copied to the caller. Missing keys decode as 0.

| DER key | symbol | struct offset | width | consumer |
|---|---|---|---|---|
| `ss` | state_state | 0x00 | u32 | keybag state flags (same bits as selector 7) |
| `sls` | state_lock_state | 0x04 | u32 | **the MKB lock state** (0/1/2/3…, see 2.2) |
| `sb` | state_backoff | 0x08 | u64 | back-off seconds remaining |
| `sfa` | state_failed_attempts | 0x10 | u32 | failed attempts |
| `sgs` | state_generation_state | 0x14 | u32 | |
| `srcd` | state_recovery_countdown | 0x1a | u64 (unaligned) | recovery countdown |
| `sms` | state_more_state | 0x22 | u64 | "more state" flags |
| `bh` | keybag_handle | 0x2a | u32 | |
| `mua` | config_max_unlock_attempts | 0x2e | u32 | |
| `uuuid` | config_user_uuid | 0x32 | 16 bytes, **OCTET STRING** | |
| `sas` | state_assertion_set | 0x42 | u8 (not returned to callers) | |
| `sgpe` | state_grace_period_enabled | 0x43 | u8 (not returned) | |
| `lt` | lock_time | 0x44 | u64 (not returned) | |
| `cxw` | cx_window | 0x4c | u64 (not returned) | |

The service currently emits `ss sls sb sfa sgs sas sgpe srcd sms bh`; adding `mua` (INTEGER) is harmless and lets
"max attempts" read correctly. `uuuid` can be omitted.

#### Configuration DER (selector 31 reply / selector 30 input) — VERIFIED (`_aks_get_configuration`, `__aks_set_configuration`, `_kAKSConfig*`)

| DER key | CF key returned by `MKBGetDeviceConfigurations` | type |
|---|---|---|
| `gp` | `GracePeriod` | number (seconds) |
| `bd` | `BackOffDelay` | number |
| `mua` | `MaxUnlockAttempts` | number |
| `epp` | `EscrowPasscodePeriod` | number |
| `etp` | `EscrowTokenPeriod` | number |
| `cf` | `ConfigFlags` | number |
| `uuuid` / `guuid` | `UserUUID` / `GroupUUID` | data(16) |
| `ri` / `rti` / `rf` | `RecoveryIterations` / `RecoveryTargetIterations` / `RecoveryFlags` | number |
| `ms` / `mbe` | `MementoSupported` / `MementoBlobExists` | bool |
| `cmpg` / `cpg` | `MementoPasscodeGeneration` / `PasscodeGeneration` | number |

Selector 30 input dict additionally carries `p` (passcode bytes) or `acmh` (ACM handle), plus `bk` (`BindKEKToKB`),
`ire` (`InactivityRebootEnabled`), `oam` (`OnenessAutomaticMode`). `MKBDeviceGetGracePeriod` = `MKBGetDeviceConfigurations()["GracePeriod"]`
(VERIFIED).

### 1.2 Keybag life-cycle

| libaks function | Sel | Scalars in (in order) | Struct in | Scalars out | Struct out |
|---|---|---|---|---|---|
| `aks_create_bag(passcode, len, type, *handle)` (`_with_acm` sets flag) via `__create_bag` | **2** | 7: type(u32), -1 (sext), **passcode ptr**, len, 0, 0, acm flag(0/1) | – | 1: new handle | – |
| `aks_save_bag(handle, **data, *len)` | **3** | 1: handle | – | 0 | bag blob, buffer 0x8000 |
| `aks_unload_bag(handle)` | **4** | 1: handle | – | – | – |
| `aks_set_system(handle, sys)` / `aks_set_system_with_passcode(handle, sys, pw, len)` / `_with_acm` / `_with_opts(opts, …)` via `__aks_set_system_with_passcode` | **5** | 5: handle, system handle, **passcode ptr**, len, acm flag | – | 0 | – |
| `aks_load_bag(data, len, *handle)` | **6** | 0 | bag blob | 1: handle | – |
| `aks_invalidate_bag` | 87 | | | | |

### 1.3 Passcode operations

| libaks function | Sel | Scalars in (in order) | Out |
|---|---|---|---|
| `aks_lock_device(handle, lock_now)` | **8** when `lock_now == 0`, **32** (0x20) when `lock_now != 0` | 1: handle | – |
| `aks_unlock_device(handle, pw, len)` / `_with_acm` / `_with_opts(opts,…)` | **9** | 4: handle, **passcode ptr**, len, acm flag (0 raw passcode, 1 ACM handle) | – |
| `aks_unlock_bag(handle, pw, len)` / `_with_acm` / `_with_options(…, flags)` via `__aks_unlock_bag` | **12** | 5: handle, passcode ptr, len, flags & 1, flags | – |
| `aks_lock_bag(handle)` | **13** | 1: handle | – |
| `aks_change_secret(handle, old, oldlen, new, newlen, generation_option, *out)` / `aks_change_secret_opts` / `_se` / `_with_kek` | **15** | 12: see below | 1 scalar: new (temporary) bag handle |
| `aks_verify_password(handle, pw, len, x3, x4)` / `_memento` / `_with_acm` / `_with_opts(acm, memento, handle, pw, len, d2, d2len)` via `__aks_verify_password` | **42** (0x2a) | 5: handle, memento flag, **ptr to packed buffer**, packed length, acm flag | – |
| `aks_change_secret_epilogue(handle, pw, len)` / `_with_acm` / `_with_opts(opts, handle, pw, len)` | **105** (0x69) | 4: handle, passcode ptr, len, opts/acm flag | – |
| `aks_assert_hold(handle, type, timeout)` | **26** | 3: type(u32), timeout(u64), handle | – |
| `aks_assert_drop(handle, type)` | **27** | 2: type, handle | – |
| `aks_assert_promote` / `aks_assert_consume` | 100 / 101 | | |
| `aks_se_get_passcode_derivation` | 155 | (SE only; failure is tolerated, see 3.1) | |
| `aks_se_set_secret`, `aks_se_recover`, `aks_se_*` | 70–73, 88–95, 106, 107, 156 | SE ("Seshat") only; never reached without SE support | |
| `aks_stash_*` | 33, 34, 36, 37, 51, 53 | not on the passcode-set path | |
| `aks_prederived_*` | 30/31 (configuration) | not on the passcode-set path | |
| `aks_memento_efface_blob` / `aks_memento_get_state` | 138 / 139 | optional | |

**Selector 15 scalar layout** — VERIFIED (`_aks_change_secret_with_kek`; `aks_change_secret` and `_opts` only reorder stack args):

| idx | value |
|---|---|
| 0 | handle (sext) |
| 1 | generation option (u32) — keybagd passes **0 for single-phase, 4 for two-phase** |
| 2 | u8: 0xff from plain `aks_change_secret`, 0 from keybagd's non-SE path (SE slot) |
| 3 | **old passcode pointer** (0 when there is no current passcode) |
| 4 | old length |
| 5 | **new passcode pointer** (0 / length 0 when removing the passcode) |
| 6 | new length |
| 7, 8 | SE secret pointer, length (0, 0) |
| 9 | 0 |
| 10 | u32 (0) |
| 11 | flags: caller's "params" with bit 3 forced to `kek != NULL`. keybagd passes the XPC `withParams:` word here; **bit 2 (value 4) = the secrets are ACM handles, not passcode bytes**; bit 0 = memento |

Output: 1 scalar = handle of the changed bag (two-phase: a new temporary handle; must differ from the input handle and from -1).
Struct output only when a KEK struct is supplied (never from keybagd).

**Selector 42 packed buffer** — VERIFIED (`_aks_pack_data`, `_aks_copy_packed_data`):
`u32 count (=2)`, then per item `u32 length` + bytes + zero padding to a multiple of 4. Item 0 = passcode (empty string
pointer when NULL, length 0), item 1 = second blob (ACM reference data; length 0 from the lock screen).

### 1.4 Notifications the kernel service delivers

1. **IOKit general-interest messages on the `AppleKeyStore` service** — VERIFIED (`_AKSEventsRegister`, libaks `_aksNotificationCB`,
   MKB `_MKBEventsRegister` / `_aksNotificationCB`). Clients do
   `IOServiceAddInterestNotification(port, IOServiceGetMatchingService("AppleKeyStore"), "IOGeneralInterest", cb, ctx)`.
   Message types (`iokit_vendor_specific_msg(0x500x)` = `0xE3FF8000 | 0x5000 | n`):

   | messageType | libaks event passed to the client block | MKB event | meaning |
   |---|---|---|---|
   | `0xE3FFD00D` | 1 (through `_report_lock_state`, dict gets `h`, `ls`, `els`) | 1 | **lock state changed** |
   | `0xE3FFD00F` | 0 (through `_report_lock_state`) | 0 | **first unlock since boot** |
   | `0xE3FFD00C` | 4 | – | (not passcode related) |
   | `0xE3FFD010` | 3 | – | |
   | `0xE3FFD011` | 2 | – | |
   | `0xE3FFD012` | 5 | – | |
   | `0xE3FFD013` | 6, argument is a pointer to `{u32 handle; u8 ctx}` | – | cache flow |

   `messageArgument` for every type except `…D013` is the **keybag handle** as an integer (libaks stores `(int)arg` under
   key `"h"`). SpringBoard (`-[SBFMobileKeyBag init]`, VERIFIED) uses `AKSEventsRegister`: event 0 ->
   `_queue_firstUnlockOccurred`, event 1 -> `_queue_handleKeybagStatusChanged` (re-reads state with selector 35).
   So the kernel side must call `messageClients(0xE3FFD00D, (void *)(uintptr_t)0)` on every lock-state change and
   `messageClients(0xE3FFD00F, …)` once at first unlock.
   Stock kernel log string confirming the mechanism: `"Sending lock state change %s (%d) for handle %d (0x%x)"` (stock KC strings).

2. **Raw Mach messages to keybagd's port** — VERIFIED (keybagd `sub_10001a514`, `sub_10001a5d4`, `sub_100001140`).
   keybagd checks in `com.apple.mobile.keybagd.mach`, then calls
   `aks_register_for_notifications(port, ref)` = `IOConnectSetNotificationPort(conn, type 0, port, reference)` twice,
   with reference **0x2a** and **0x2b**. It receives with `mach_msg(…, rcv_size 0x64)` and switches on `msgh_id`:
   * `0x2a` -> drain backup keys (`aks_drain_backup_keys_info`); not passcode related.
   * `0x2b` -> "update_system_keybag": requires u32 at message offset 0x18 == 0, u32 at 0x1c = flag; runs
     `KBUpdateKeyBag(handle 0, effaceable_roll = (flag == 0))`, i.e. **keybagd re-saves `systembag.kb` with a fresh
     `aks_save_bag`**. Stock kernel string: `"keybagd has not registered for system keybag update notifications"`.
     This is the hook to persist changed counters; optional.
   * `0x2c` -> "aks notification for recovery completion".
   The owned service may simply accept `registerNotificationPort` and never send.

3. **Darwin notification `com.apple.mobile.keybagd.lock_status`** — observed by 70 images of the shared cache (Security,
   LocalAuthenticationCore, BacklightServicesHost, …) and it launches `applekeystored` (analytics only). **Poster NOT found** —
   VERIFIED negatives: keybagd, MKB and libaks import no `notify_*` symbol; no on-disk binary under `/usr/libexec`, `/usr/sbin`,
   `/usr/bin`, `/sbin`, `/System/Library/{CoreServices,Frameworks,PrivateFrameworks}` contains the name or imports
   `kMobileKeyBagLockStatusNotifyToken`; a scan of all 70 cache images for code that loads the string (or its CFString) and then
   calls `notify_post` found none; the stock kernelcache contains the name only inside sandbox profile data. MKB merely exports
   the name (`kMobileKeyBagLockStatusNotifyToken`, also `…passcode_threshold`, `…user_changed`, `…user_started`).
   Settle it on the device: `notifyutil -w com.apple.mobile.keybagd.lock_status` while a lock-state message is sent. If nobody
   posts it, an owned user-space helper can (`AKSEventsRegister` block -> `notify_post`).

---

## 2. How "passcode is set" is decided

### 2.1 Keybag state flags (selector 7 scalar, and DER `ss`)

VERIFIED bits: bit 0, 1, 2, 13, 22, 30 individually (callers below); the complete order is VERIFIED-by-construction from
keybagd's analytics function `sub_1000154c8`, which extracts bits 1…30 of `ss` in sequence into consecutive fields whose
names are the consecutive `keybag_state_*` names of its analytics format string.

| bit | name | verified by |
|---|---|---|
| 0 | locked | RECALLED name; position by exclusion (bit 1 is the first named) |
| 1 | `no_pin` (no passcode) | analytics order |
| 2 | `been_unlocked` (unlocked since boot) | `MKBDeviceUnlockedSinceBoot` = `(aks_get_lock_state >> 2) & 1` |
| 3 | `passcode_threshold` | analytics order |
| 4 | `mesa_token` | " |
| 5 | `recovery_required` | " |
| 6 | `not_recoverable` | " |
| 7 | `stash_unlocked` | " |
| 8 | `escrow_unwrap_required` | " |
| 9 | `smdk_entangled` | " |
| 10 | `staged_manifest` | " |
| 11 | `se_unrecoverable` | " |
| 12 | `se_recovery_required` | " |
| 13 | `se_entangled` | `KBChangeSystemSecret` reads bit 13 as "se_bound" |
| 14 | `se_healthy` | " |
| 15 | `se_been_unlocked` | " |
| 16 | `art_loaded` | " |
| 17–20 | `xart_unlock_policy`, `xart_policy_cached`, `xart_policy_dirty`, `xart_policy_enforced` | " |
| 21 | `ps_entangled` | " |
| 22 | `from_xart` | `KBisxARTBasedKeyBag` = `(aks_get_lock_state >> 22) & 1` |
| 23 | `allow_test_keys` | " |
| 24 | `remote_session_unlocked` | " |
| 25 | `has_group_seed` | " |
| 26 | `been_passcode_unlocked` | " |
| 27–29 | `has_auto_recovery`, `has_lkgp_recovery`, `has_fv_recovery` | " |
| 30 | `has_memento_blob` | last extracted (`lsr #30`) |

### 2.2 MKB lock state (DER `sls`)

* `MKBGetDeviceLockState(options)` returns **`sls` verbatim** (struct offset 4) when the call succeeds — VERIFIED.
  It uses selector 17, or 35 when `options["ExtendedDeviceLockState"]` is true.
* `-[MCPasscodeManager isPasscodeSet]` = `MKBGetDeviceLockState(NULL) != 3` — VERIFIED. `-[MCProfileConnection isPasscodeSet]`
  forwards to it. This is what Settings' passcode pane consults.
* SpringBoard: `-[SBFMobileKeyBag _queue_aksDeviceState]` calls **`aks_get_extended_device_state(0, …)` directly** (selector 35),
  `_queue_keyBagInfo` builds: ExtendedLockState = `sls`; LockState = `sls` with 5,6,7 mapped to 0; KeyBagState = `ss`;
  BackOff = `sb`; FailedAttempts = `sfa`; RecoveryCountdown = `srcd`; PermanentlyBlocked / ShouldWipe from
  `MKBGetDeviceLockStateInfo` (`pb`, `sw`, only supplied by keybagd for non-zero handles) — VERIFIED.
  `-[SBFMobileKeyBagState lockState]` maps `sls` through the table `[0,2,1,3,4,5,6,7]`; `hasPasscodeSet` = mapped state != 3;
  `isEffectivelyLocked` = mapped state in {1, 2, 6} (mask 0x46) — VERIFIED.
* `MKBGetDeviceLockStateInfo(NULL)` (handle 0) returns `{ "ls": sls, "state": ss, "boff": sb, "fa": sfa, "countdown": srcd }` — VERIFIED.

| `sls` | meaning | SBF state | effectively locked |
|---|---|---|---|
| 0 | unlocked (passcode set) | 0 | no |
| 1 | locked | 2 | yes |
| 2 | locking (grace period running; RECALLED name) | 1 | yes |
| **3** | **disabled = no passcode** | 3 | no |
| 4 | (blocked / RECALLED) | 4 | no |
| 5, 6, 7 | extended-only states (reported as 0 by the non-extended view) | 5, 6, 7 | 6 only |

### 2.3 Truthful "no passcode" encoding for the owned service

* DER `sls` = **3**, DER `ss` = **0x6** (`no_pin | been_unlocked`), selector 7 scalar = **0x6**.
* With a passcode set and unlocked: `sls` 0, `ss` 0x4 (+ bit 26 once unlocked by passcode); locked: `sls` 1, `ss` 0x5
  (0x1 before the first unlock after boot).

Today's `sls = 0` is exactly why `isPasscodeSet` is true. `sheng-aks-sls=3` already flips MC/SpringBoard; selector 7 should
change to 0x6 at the same time for consistency.

---

## 3. Call sequences

### 3.1 Turning the passcode ON / changing / removing

Client side — VERIFIED:
`MKBKeyBagChangeSystemSecret(old, new, opaque)` and `__MKBKeyBagChangeSystemSecretOpts` ->
`-[MKBKeyStoreDevice changeSystemSecretFromOldPasscode:ToNew:withOpaqueData:withParams:]` -> XPC `com.apple.mobile.keybagd.xpc` ->
`-[KBXPCService changeSystemSecretfromOldSecret:oldSize:toNewSecret:newSize:opaqueData:withParams:reply:]`.
The caller needs entitlement `com.apple.keystore.device`; secrets longer than 0x400 bytes are refused; passcodes travel through
a file handle. Params: `OverrideMemento`, `UseMementoBlob` options; `…WithACM` sets the ACM flag (bit 2).
**Who calls it from Settings — VERIFIED:**
* `PasscodeAndBiometricsSettings` (`PABSPasscodeLockController`) decides the row titles with `isPasscodeSet` (MC, section 2.2) and
  starts `showLocalAuthenticationPasscodeChangeFlowFromPresentingController:title:passcodePrompt:withCompletion:` — the passcode
  entry UI is a LocalAuthentication flow. `Preferences.framework` still has the older `DevicePINController` route that calls
  `-[MCProfileConnection changePasscodeFrom:to:outError:]` and `unlockDeviceWithPasscode:outError:`.
* Both end in `profiled`: `-[MCProfileServicer changePasscode:oldPasscode:isRecovery:skipRecovery:completion:]` converts each
  string with `+[MCExtractablePasscodeContextWrapper contextWrapperForExtractablePasscode:outError:]` and forwards to
  `changePasscodeWithOldPasscodeContext:newPasscodeContext:…` -> `-[MCPasscodeManagerWriter changePasscodeWithOldPasscodeContext:newPasscodeContext:skipRecovery:senderBundleID:outError:]`,
  which checks `mayChangePasscode`, `isDeviceUnlocked`, re-creates the wrappers with
  `contextWrapperFromExternalizedContext:` (`ACMContextCreateWithExternalForm`), reads the passcode back
  (`ACMContextGetData(ctx, 7, …)`) for length/characteristics/history, then calls
  **`MKBKeyBagChangeSystemSecretWithACM(oldExternalizedContext, newExternalizedContext, opaquePlist, {OverrideMemento…})`**.
  `profiled` imports no non-ACM variant (`nm -u`: only `MKBKeyBagChangeSystemSecretWithACM`,
  `MKBKeyBagChangeSystemSecretWithEscrowWithACM`). `_MCGestaltHasSEP` only gates the passcode-generation cache calls, not this.
* The wrapper is built by `+[MCACMContextWrapper externalizedContextForSecretData:dataType:…]`:
  `ACMContextCreate` -> `ACMContextSetData(ctx, type 7, bytes, len)` -> `ACMContextGetExternalForm` (16 bytes). If any of these
  fails the error is `PASSCODE_ERROR_CANNOT_CREATE_PASSCODE_CONTEXT_WRAPPER` and AppleKeyStore is never reached.
* Consequence: on this path selector 15 / 5 / 105 arrive with the **ACM flag** (selector 15 flags bit 2, acm scalar = 1) and
  the "secret" pointers reference **16-byte ACM external forms**; the kernel service has to resolve them to the bytes stored as
  context data type 7 (the stock AppleKeyStore kext asks the ACM kext; here both would be owned code).
* After success `profiled` reads `MCKeybagCurrentPasscodeGeneration` / `MCKeybagMementoPasscodeGeneration`
  (`MKBGetDeviceConfigurations`: `PasscodeGeneration`, `MementoPasscodeGeneration`), stores its public/private passcode dicts and
  calls `isPasscodeSet` again — so `sls` must have left 3 by then.

keybagd `KBChangeSystemSecret` (`sub_10001e200`) — VERIFIED order:

1. `aks_get_system(handle, &sys)` (sel 14) — **must succeed**.
2. `aks_get_lock_state` (sel 7): bit 13 -> "se_bound".
3. (only when params bit 0) `aks_memento_get_state` (sel 139).
4. SE support probe (`sub_10001d77c`, NFC/Seshat). Without it "subject-to-seshat" = 0.
5. `aks_se_get_passcode_derivation` (sel 155) — failure only logs "failed to get se derivation".
6. Non-SE branch `KBChangeSystemNonSeSecret` (`sub_10001c38c`):
   1. `KBisxARTBasedKeyBag(handle)` = sel 7 bit 22. 1 -> **single phase**, 0 -> **two phase**.
   2. `aks_change_secret_opts` (sel 15) with generation option 0 (single) / 4 (two), flags = params, out = `&temp`.
      Failure -> "change-secret failed %x".
   3. two phase: `temp` must be != -1 and != handle ("temp handle is invalid"). Then for handle 0
      `KBSaveSystemBagHandle(temp, "/private/var/", opaque, 1, 0)`: `aks_save_bag(temp)` (sel 3) -> plist
      `{KeyBagKeys: blob, OpaqueStuff, BackupKeyBagKeys}` -> `KBSaveKeyBag` -> `/private/var/keybags/systembag.kb`.
      Failure -> "unable to save bag %d".
      single phase: the same save with the handle itself.
   4. two phase only: `aks_set_system_with_opts(acm, temp, handle, newpw, newlen)` (sel 5: `[temp, handle, newpw, len, acm]`).
      Failure -> "set-system failed %d", then the old bag is re-persisted.
   5. `aks_change_secret_epilogue_with_opts(acm, handle, newpw, newlen)` (sel 105). Failure -> error returned.
   6. two phase only: `aks_unload_bag(temp)` (sel 4).

Everything in steps 6.2–6.5 must return 0. Removing the passcode is the same call with an empty new secret; setting one from
"no passcode" has an empty old secret.

`KBSaveKeyBag` storage dependency — VERIFIED (`sub_10001b694`, `sub_100005418`, `sub_100002b38/2c5c`):
* if `IODeviceTree:/defaults` has property **`no-effaceable-storage`**, or the bag is xART based: plain plist written to
  `systembag.kb.writing`, renamed;
* otherwise the plist is AES-encrypted with a random key whose 0x34-byte "wipe info" is stored through the
  **`AppleEffaceableStorage`** IOService (`IOConnectCallMethod` selector 6 store, 5 load, "blastable bytes"). Without that service
  the save fails ("Can't find EffaceableStorage kext!") and the passcode change fails.

Boot-time load (`load_devicebag`, `sub_100012b7c`) — VERIFIED:
`KBLoadSystemKeyBag()` reads `systembag.kb`; `aks_get_system(0)`; **if that returns `0xe00002f0` (not found) and a plist exists**:
`aks_load_bag(KeyBagKeys)` (sel 6) -> `aks_set_system(h, 0)` (sel 5) -> `aks_unload_bag(h)`; then `aks_get_system(0)` again and, on
success, `KBUpdateKeyBag` re-saves. This gives a persistence channel that needs no kernel file I/O: the blob returned by
selector 3 is ours.

### 3.2 Locking

* `MKBLockDevice(options)` — VERIFIED: `lock_now = options["LockDeviceNow"]`; `aks_lock_device(handle 0, lock_now)` ->
  selector **8** (respect the grace period) or **32** (lock immediately); on success it asynchronously sends XPC `Event:8` to keybagd.
* `MKBLockDeviceNow` -> selector **32**.
* SpringBoard: `-[SBFMobileKeyBag lockSkippingGracePeriod:endingContinuityUnlock:]` -> `MKBLockDevice` with
  `{LockDeviceNow: true}` when skipping the grace period — VERIFIED.
* After the state change the kernel must send `0xE3FFD00D`.

### 3.3 Unlocking from the lock screen

`-[SBFMobileKeyBag unlockWithOptions:error:]` -> `MKBUnlockDevice(passcodeData, {SkipSE: …})` — VERIFIED (raw passcode, not ACM).
`MKBUnlockDeviceForACMRef` — VERIFIED:

* normal: `aks_unlock_device_with_opts(0, handle, bytes, len)` -> **selector 9** `[0, ptr, len, 0]`;
* `VerifyOnly` or `UseMementoBlob`: `aks_verify_password_with_opts` -> **selector 42**;
* result handling: `0` success; `0xe007c014` treated as success plus "SE enroll" request (returns MKB 0);
  `0xe007c015` -> SE unlock via keybagd; `0xe00002d8` -> `MKBKeyBagChangeSystemGeneration(…, 3)` then success;
  anything else goes through `convertAKSErrorToMKB`. keybagd is only told start/success/failure for non-zero handles.

`convertAKSErrorToMKB` (VERIFIED) with MC's own strings for the MKB codes (VERIFIED, `-[MCPasscodeManager _mkbErrorStringForResult:]`):

| kernel return | MKB | MC string |
|---|---|---|
| 0 | 0 | Success |
| `0xe00002ce` (kIOReturnNotReadable) | **-3** | **Invalid Secret** -> the "wrong passcode" answer |
| `0xe00002c1`, `0xe00002e2` | -2 | Device Locked |
| `0xe00002c2` | -17 | Invalid Arguments |
| `0xe00002c9` | -9 | Invalid Bag |
| `0xe00002d8`, `0xe007c00e` | -13 | MKB Not Ready |
| `0xe00002f0` | -8 | MKB Not Found |
| `0xe007c008`, `0xe007c015` | -14 | Policy Error - Device Unlock Disabled (back-off / blocked) |
| `0xe007c013` | -20 | Decode Error |
| `0xe007c018` | -19 | Bad Data |
| `0xe007c014` | 0 | (success) |
| other | -1 | MKB Error ("Unexpected AppleKeyStore error") |

Failed attempts and back-off are not in the return value: SpringBoard re-reads selector 35 (`sfa`, `sb`) after the
`0xE3FFD00D` message / after the attempt; `maxUnlockAttempts` comes from `MKBGetDeviceConfigurations()["MaxUnlockAttempts"]`
(selector 31; nil-tolerant).

---

## 4. Other services on the passcode path

| Service | Who | Needed? |
|---|---|---|
| `AppleKeyStore` (IOResources child, matching name, user client type 0) | everyone | yes (owned) |
| `AppleEffaceableStorage` (selectors 5/6, 0x34-byte blob) | keybagd `KBSaveKeyBag` / `KBLoadLoadKeyBagFile` | **yes, unless** `IODeviceTree:/defaults/no-effaceable-storage` exists or state bit 22 (`from_xart`) is reported |
| `AppleCredentialManager` (ACM) | MC framework, LocalAuthenticationCore, keybagd, Preferences each link ACMLib statically; `profiled` passes ACM external forms; stock kernel ACM tracks `kACMDeviceLockState{Unlocked,Locked,Disabled}` from AKS | **yes for every Settings passcode path**; absent from the use kernel today (`rounds/apple-services/STATUS.md`: none of the Apple security kexts are loaded) |
| NFC secure element ("Seshat", `NFSeshatSession`, `com.apple.mobile.keybagd.nfcd.hw.state`) | keybagd | no; probe fails -> non-SE branch |
| `AKSAnalytics` IOService | `applekeystored` (launch-on-match) | no |
| Biometric (`biometrickitd`, Mesa/Pearl) | not on the passcode path | no |

ACM client transport — VERIFIED (ACMLib inside ManagedConfiguration: `_init`, `_ioKitTransport`, `_performCommand`, `_LibCall_BuildCommand`):
* `IOServiceGetMatchingService(IOServiceMatching("AppleCredentialManager"))`, `IOServiceOpen(type 0)`; missing service -> error -5.
* One method only: `IOConnectCallStructMethod(conn, selector 0, command, len, reply, &replyLen)`.
* Command header (8 bytes): `u32 0x53435244` (bytes `44 52 43 53`), `u8 command`, `u8 0`, `u8 0`, `u8 2`, then the payload.
* Commands seen on the passcode path:

  | ACMLib call | command | payload / reply |
  |---|---|---|
  | `ACMContextCreate` / `…WithFlags` | 0x24 (0x34 when flag bit 0), fallback **1** when the first returns -3 | reply 0x15 bytes (new) / 0x11 bytes (legacy) |
  | `ACMContextCreateWithExternalForm` | 0x25, fallback 0x12 | 16-byte external form in |
  | `ACMContextDelete` | 2 | 16 bytes in |
  | `ACMContextGetExternalForm` | 0x13 | 16 in, 16 out |
  | `ACMContextSetData` | 0x28 | context + data type (7 = extractable passcode) + bytes |
  | `ACMContextGetData` | 0x29 | context + data type -> bytes |

  Payload field layouts were not decoded (next research step if an owned ACM is chosen).
* `Preferences.framework` also calls `ACMKernelControl`; LocalAuthenticationCore (`LACACMHelper`) uses `ACMContextCreateWithFlags`,
  passphrase credentials (`replacePassphraseCredentialWithPurpose:`), `ACMEncryptDataEx` / `ACMDecryptDataEx`. The LocalAuthentication
  passcode-change UI therefore needs more of ACM than the six commands above; how much was not traced.
* LocalAuthentication's own "is a passcode set" (`LACPasscodeHelperPasscodeStateManagedSettings`, `LACPasscodeUserHelper`) also
  goes through `isPasscodeSet` (MC) — VERIFIED — so it follows `sls` like everything else.

The lock screen does **not** need ACM: SpringBoard passes raw passcode bytes (section 3.3).

---

## 5. Minimal implementation plan for the owned kernel service

### 5.1 Selector table to add or change

| Sel | Name | Inputs | Outputs | Behaviour |
|---|---|---|---|---|
| 7 | get_lock_state | 1 scalar | 1 scalar | flags: no passcode `0x6`; unlocked `0x4` (`|0x4000000` after a passcode unlock); locked `0x5`/`0x1`. Keep bit 22 clear unless single-phase is chosen (5.3). |
| 17, 35 | device state | 0–1 scalar | DER | `ss` = same flags, `sls` = 3 / 0 / 1 / 2, `sfa`, `sb`, `mua`, `sgpe`. |
| 14 | get_system | 0–1 scalar | 1 scalar | 0 once a system bag exists. To use keybagd persistence return `0xe00002f0` until selector 5 installed one (5.3). |
| 2 | create_bag | 7 scalars | 1 scalar | allocate a bag object (optional; only for user-session bags). |
| 3 | save_bag | 1 scalar | struct ≤ 0x8000 | serialise the bag: magic, version, salt, iterations, verifier, grace period, max attempts, counters. |
| 4 | unload_bag | 1 scalar | – | drop a temporary handle. |
| 5 | set_system | 5 scalars `[bag, system, pw ptr, len, acm]` | – | make `bag` the system bag (handle 0); copy the temp bag's verifier. |
| 6 | load_bag | struct in | 1 scalar | parse the blob written by 3, return a new handle; reject unknown magic with `0xe00002c2`. |
| 8 | lock_device | 1 scalar | – | if a passcode exists: start the grace timer, or lock at once when grace = 0; `sls` 2 while pending. |
| 32 | lock_device_now | 1 scalar | – | lock immediately. |
| 9 | unlock_device | 4 scalars `[h, ptr, len, acm]` | – | `copyin`, verify; ok -> unlocked, counters reset, `0xE3FFD00D` (+ `0xE3FFD00F` first time); wrong -> `0xe00002ce`, `sfa++`, back-off; in back-off -> `0xe007c008`. No passcode set -> success. |
| 12, 13 | unlock_bag / lock_bag | 5 / 1 scalars | – | same as 9 / 32 for the system handle; keep succeeding for others. |
| 15 | change_secret | 12 scalars | 1 scalar | verify old (index 3/4) unless no passcode; build the new verifier from index 5/6 (empty = remove); two-phase (index 1 == 4): return a new temp handle holding the new verifier; single-phase: apply and return the same handle. Wrong old -> `0xe00002ce`. |
| 105 | change_secret_epilogue | 4 scalars | – | commit: state becomes "passcode set, unlocked" or "no passcode"; send `0xE3FFD00D`. |
| 42 | verify_password | 5 scalars | – | `copyin` packed buffer, item 0 = passcode; verify without changing lock state; same errors as 9. |
| 30 | set_configuration | 3 scalars | – | parse DER: `gp`, `mua`, `bd`; store in the bag. |
| 31 | get_configuration | 1 scalar | DER | `gp`, `mua`, `bd`, `cpg`, `ms`=0, `mbe`=0. |
| 26, 27 | assert hold / drop | 3 / 2 scalars | – | keep the device from locking while held (lock assertions); at minimum succeed. |
| 139, 155, 70–73, 88–95 | memento / SE | – | – | return `0xe00002c7` (unsupported); callers tolerate it. |
| – | `registerNotificationPort` | port, type 0, ref 0x2a/0x2b | – | accept and remember; optional `msgh_id 0x2b` to make keybagd re-save. |

### 5.2 State machine

```
NO_PASSCODE (sls 3, ss 0x6)
   -- sel 15 + 105 with non-empty new secret --> UNLOCKED
UNLOCKED (sls 0, ss 0x4|bit26)
   -- sel 8 with grace > 0 --> LOCKING (sls 2)   -- timer or sel 32 --> LOCKED
   -- sel 8 with grace = 0, sel 32, sel 13(0) --> LOCKED
   -- sel 15 + 105 with empty new secret --> NO_PASSCODE
LOCKED (sls 1, ss 0x5; 0x1 before first unlock after boot)
   -- sel 9 correct --> UNLOCKED   (first time: also 0xE3FFD00F)
   -- sel 9 wrong --> LOCKED, sfa++, back-off schedule; reply 0xe00002ce
boot with a persisted passcode --> LOCKED with been_unlocked clear
```
Every transition sends `messageClients(0xE3FFD00D, handle 0)`.

Key wrapping (selectors 10/11) should keep answering in every state at first: class keys are not passcode-derived in this
design, so a locked device does not hide keychain items; that matches the service's existing "no data protection" statement.

### 5.3 Persistence — two options

A. **keybagd's own file** (no kernel I/O): report `aks_get_system` = `0xe00002f0` until a bag is installed; keybagd then loads
   `systembag.kb` (selector 6 -> 5 -> 4) at boot and saves through selector 3 on every passcode change. Requires
   `no-effaceable-storage` in `/defaults` (or an `AppleEffaceableStorage` stub) and that a first bag gets created — stock devices
   create it at restore time (`mobile_obliterator` -> `MKBKeyBagCreateSystemWithACM`, `keybagd --init`); on this device a missing
   file means "No system keybag found on filesystem", then `aks_get_system` must still succeed or keybagd reports
   "failed to load system bag". So: return success with an implicit empty bag when no blob was loaded by a deadline, or ship
   a seed `systembag.kb`.
B. **Own blob on own storage**: keep `aks_get_system` = 0 as today and store `{salt, iterations, verifier, gp, mua, sfa}` where the
   kernel already persists data. Simpler boot ordering; keybagd's save in step 6.3 still has to succeed, so selector 3 and the
   effaceable-storage condition are needed in both options.

Persist: verifier (salted, iterated hash of the passcode), salt, iteration count, grace period, max attempts, failed-attempt
counter and back-off deadline, passcode generation.

### 5.4 Suggested order of work

1. **State only** (small, safe): `sls` 3 + flags 0x6 on selectors 7/17/35 -> Settings shows "Turn Passcode On", SpringBoard has no
   passcode. Check that nothing regresses (keychain classes, `MKBDeviceUnlockedSinceBoot` stays true through bit 2).
2. **Kernel passcode core** behind a boot-arg: selectors 15, 105, 9, 8/32, 42, 3, 5, 6, 4, 30/31 + messages `0xE3FFD00D/F`,
   driven first from the owned test helper with raw passcodes (`MKBKeyBagChangeSystemSecret` needs the `com.apple.keystore.device`
   entitlement; the helper already carries custom entitlements). This proves lock / unlock / wrong passcode / back-off / reboot
   persistence on the real lock screen without touching ACM.
3. **Storage condition for keybagd**: add `no-effaceable-storage` to `/defaults` in the device tree (or stub `AppleEffaceableStorage`).
4. **ACM**: an owned `AppleCredentialManager` service (struct selector 0, commands above) with an in-kernel lookup
   "external form -> data type 7" used by selectors 15/5/105/9/42 when the ACM flag is set; then the Settings UI path.

### 5.5 Unknowns, in order of risk

1. **ACM depth.** The Settings flow is LocalAuthentication UI + `profiled` + ACM. Verified: the transport, the command ids and
   that the AppleKeyStore secrets are ACM external forms. Not verified: command payload layouts, which further ACM commands
   coreauthd / the LA passcode-change UI need (policy evaluation, passphrase credentials, environment variables such as the
   device lock state), and whether the LA flow stores the new passcode as context data type 7 or as a credential.
2. Who posts `com.apple.mobile.keybagd.lock_status` (section 1.4 item 3) — needs one observation on the device.
3. Semantics of generation option 4 and of `sgs` for key rolling (`MKBKeyBagChangeSystemGeneration`); only call shapes were read.
   The safe choice is the two-phase contract exactly as keybagd drives it (temp handle != handle, != -1).
4. Selector 8 vs 32: the numbers are verified, the "8 honours the grace period" meaning is RECALLED.
5. keybagd's first-boot behaviour when `aks_get_system` succeeds but `systembag.kb` is missing ("failed to open ondisk keybag,
   failing UpdateKeyBag") is what the device does today and evidently survives; with option A of 5.3 the ordering changes and
   must be tested.
6. Bit 0 of the state flags as "locked" and `sls` 2 / 4 names are RECALLED; SpringBoard's use of 1/2/6 as "effectively locked"
   is verified.
