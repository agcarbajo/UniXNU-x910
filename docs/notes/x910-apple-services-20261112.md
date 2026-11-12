# Apple services — verified 2026-11-12 baseline

Goal: **native** Apple Music and App Store on X910 iPadOS 27.0.1, including
licensed playback and legitimately purchased app downloads. No alternative
clients, bypasses or Apple binary modification.

## Environment / execution bridge

- Mac self-hosted GitHub Actions runner: macOS 15.7.9 x86_64.
- TWRP: 3.7.1_12-0, one ADB recovery device, battery 100% on first preflight.
- Camera: OBS WebSocket via `~/Documents/PS4 Camera/obs_shot.py`.
- ADB: Google Platform Tools in `~/x910-work/ipados/tools/platform-tools/adb`.
- Current use28 approved and **five local artifact hashes match five ESP hashes**.
- No ESP, iPadOS root or Data files were changed in the 2026-11-12 baseline.

Evidence:
- [Read-only TWRP preflight](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43239605711)
- [Signed-out use28 boot/smoke/return](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43240883430)
- [Issue with job summary](https://github.com/agcarbajo/UniXNU-x910/issues/17)

## Signed-out smoke test, 2026-11-12 14:50–14:51 UTC

Unmodified approved use28 booted, authenticated remote helper became ready,
FrontBoard successfully accepted opens of `com.apple.AppStore` and
`com.apple.Music`, OBS recorded each UI, and a helper-command reboot
returned the device to TWRP.

Observed through actual camera photographs, not inferred from open response:
- **App Store**: full-viewport white/blank page with status bar; no
  storefront content or sign-in prompt visible.
- **Music**: navigation sidebar, Search / Inicio / Radio, Biblioteca,
  playback controls and top labels are visible. The main content panel
  remains white/empty ("Sin contenido"). No playable catalog shown.
- The rest of SpringBoard and its icons/widgets rendered normally.

Initial process queries:
- `fairplayd.A2`: reported absent at query time.
- `adid`, `amsaccountsd`, `appstored`, `itunesstored`, `akd`:
  reported present.
- Helper's *independent* anonymous public
  `https://bag.itunes.apple.com/bag.xml` request contained HTTP 200.
  This **does not establish** that Music/AMS's own asynchronous bag
  requests completed.
- No Apple Account sign-in attempted. No FairPlay license requested or
  playback attempted.

**Interpretation:** network/TLS reachability to the public Apple bag and
the launch of the two apps are verified. Their public catalog UX is
not operational. The absent fairplayd sample plus 2026-11-10
`rounds/apple-services/STATUS.md` make FairPlay/service initialisation
a strong lead, not yet a uniquely proven cause of the white storefront.

## Follow-up

- [Settings + FairPlay read-only observation](https://github.com/agcarbajo/UniXNU-x910/issues/19)
  (a separate one-boot round; inspect this run's status/evidence before
  drawing conclusions).
- If Settings shows a sign-in entry, stop at that UI. Do not enter Apple ID,
  password or 2FA from automation. Original 2026-11-10 report states the
  software keychain wraps using an ADT-derived **non-secret** key, so do
  not treat it as Secure Enclave-grade protection.
- Before any real login, review the synthetic non-conflicting ADT
  `bl13id` for Apple-facing tests, and consider account/key material
  security. Do **not** publish private identifiers, tokens or raw
  FairPlay material to GitHub Actions logs/artifacts.
- Continue with minimally scoped launchd/IOKit/XPC and AMS
  diagnostics. Never infer license authorisation from public HTTP 200.
- Test rounds must restore the **current** approved use28 and
  verify hashes on recovery. Preserve Android, Ubuntu, GPT and Data.

## Settings and FairPlay status (second live round)

- [GitHub Actions run #43242682976](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43242682976),
  [Issue #19](https://github.com/agcarbajo/UniXNU-x910/issues/19).
- **Native Settings UI displays the Apple Account sign-in banner** in the
  sidebar ("Cuenta de Apple — Inicia sesión ..."). No tap, no credentials.
- One **early** Settings photograph showed "Jueves 1 de enero", compatible
  with the default Unix epoch while the wall clock was unsynchronized.
  Later screenshots in the *same boot* showed "Jueves 12 de noviembre",
  corroborating a wall-clock jump during startup. Exact boot timebase,
  sync daemon and effect on early AMS tasks remain unproven.
- Both native apps still failed to load public content after correct time:
  App Store white; Music sidebar but empty pane.
- Fairplayd.A2 was **not running** at startup, after App Store, or after
  Music on the three discrete `alive` probes. It could have run and exited
  between samples; absence is not a direct trace of its exit.
- Commands `ioclass com_apple_driver_FairPlayIOKit`,
  `jobs fairplay`, `kctest read` each returned over the helper.
  **The summary stores transport status only, not IORegistry count,
  jobs boolean or SecItem status.** Do not misrepresent them as verified
  driver/keychain functionality until parsed result fields are collected.
- TWRP returned; no firmware, ESP, Data or Apple credentials modified.

The next targeted test [Issue #22](https://github.com/agcarbajo/UniXNU-x910/issues/22)
only opens the native account sign-in panel by tapping the visible banner.
No login or 2FA is automated.


## Native Apple Account sign-in choice — reached, 2026-11-12

**Milestone achieved:** [Issue #22](https://github.com/agcarbajo/UniXNU-x910/issues/22),
[Actions run #43244604247](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43244604247).

The unchanged, approved use28 (r106) passed five ESP/local hashes and
booted. Authenticated helper opened native Settings, waited for the boot-time
clock to settle, sent one HID tap to the visible Apple Account sign-in banner
at normalised coordinates (0.18, 0.17), and the OBS camera recorded **the
original Apple Account sign-in method selector**, with two options:

- **"Usa otro dispositivo Apple"**
- **"Inicia sesión manualmente"** (email or phone and password).

The same modal persisted in snapshots 20 and 43 seconds after the tap. This
proves the native sign-in interface is accessible; it **does not** demonstrate
that actual Apple ID authentication succeeds, that credentials can be
securely stored, that App Store shows its public catalog, or that FairPlay
DRM licenses are issued.

No sign-in, account input, 2FA, code or private Apple data was used. No
partition or kernel files were changed. At the end the tablet **returned
to TWRP**, verified by ADB. See the short-lived *private* Actions artifact
"x910-apple-services-baseline" for the screenshots.

**Stop point for user interaction / credentials**: the active use28 uses
a software-only AppleKeyStore configuration, while the 2026-11-10
Apple-services experiment documents a wrap key derivable from public ADT
material; it does not provide Secure Enclave-grade credential protection.
Do not instruct the owner to enter their real Apple ID/password/2FA without
reviewing the operational and account-security risks. A screenshot of a
sign-in modal is **not** a proof that authentication or FairPlay works.
The current run is complete and the device is in recovery; a later
manual login would require booting an approved configuration first.

Next safe engineering work can focus on authenticated-but-redacted
launchd/IOKit status, the boot-time 1970 clock discontinuity, trustworthy
AMS network/OSLog diagnostics, and hardening the key storage/identity,
without modifying Apple DRM internals, forging licenses or relaxing
Apple code signature validation.

## Measurements of original use28 services — 2026-11-12

[Issue #26](https://github.com/agcarbajo/UniXNU-x910/issues/26) and
[Actions run #43254800278](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43254800278).

- Five local and ESP hashes matched approved use28; no partition writes.
- FairPlayIOKit had exactly **one registered IOKit service**, early and late.
  This proves registration, not working DRM methods.
- Five of five predefined *public* Keychain test items (ak, aku, ck, cku,
  akpu) read with OSStatus 0. Does not prove token or SEP security.
- fairplayd.A2 was absent at each discrete process check, before and after
  launching the apps. It could still run briefly between checks.
- The launchd disabled-jobs list had zero entries matching fairplay. This
  does not by itself prove the job was registered or successfully spawned.
- Early helper timestamps were 136–150 seconds after Unix epoch; the same
  boot reached the correct November 2026 timestamp after Wi-Fi sync.
- App Store remained a white page even after the clock became correct.
- The Music observation photo captured **SpringBoard Home**, not Music,
  despite an accepted open-fbs helper command. This requires differentiating
  launch failure from early app exit, using timed photos and process liveness.
- Return to TWRP was independently verified with ADB. No reply to the
  remote reboot command is not proof that reboot failed, as the socket closes.

These observations do not establish successful FairPlay licensing,
Apple Account login, or a usable Music/App Store storefront.

## Music launch stability — 2026-11-12

[Issue #28](https://github.com/agcarbajo/UniXNU-x910/issues/28),
[Actions run #43257072148](https://github.com/agcarbajo/UniXNU-x910/actions/runs/43257072148).

The unchanged, hash-matched, approved use28 was booted after verifying TWRP,
battery and host free space. After clock synchronization, the helper used both
original launch paths: FrontBoard (open-fbs) and LaunchServices (open-app).

- Both launch commands were accepted.
- The **Music process was running at 8 seconds and 30 seconds** after each
  opening. The earlier Home Screen photograph did not establish a crash.
- OBS photographs show the **original Music sidebar, playback controls,
  Search, Inicio, Radio and Biblioteca**. The content panel is still empty
  or shows a persistent **Cargando...** spinner at 30 seconds. Thus the
  actual catalog remains nonfunctional.
- amsaccountsd and medialibraryd were alive at the four checkpoints.
  musicd was not running at those checkpoints (may be demand-launched).
- fairplayd.A2 was not running at any sample; discrete checks do not
  conclusively show it never starts or the reason it exits.
- The helper was never asked for credentials, licenses or sensitive
  identities; no iPadOS/ESP/Data partition writes were made.
- **Return to TWRP was verified** after the test.

Next technically useful phase: investigate the registered launchd job and
the legitimate AMS request lifecycle (after clock synchronization), using
redacted status and timestamped logs, without patching Apple DRM binaries,
forging licenses, or assuming the software-only Keychain is secure for
real Apple Account credentials.
