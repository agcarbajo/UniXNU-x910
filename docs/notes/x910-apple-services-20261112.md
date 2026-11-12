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
