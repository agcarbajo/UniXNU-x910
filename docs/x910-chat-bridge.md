# ChatGPT ↔ GitHub Actions ↔ X910 Mac (initial bridge)

This branch is **read-only**. It never executes any `rounds/`, `flash_*`,
`deploy_*`, ESP installers or TWRP partition writers.

## Runner setup (owner performs these steps)

In this private repository, open **Settings → Actions → Runners → New self-hosted runner**.
Follow GitHub's instructions for the Mac architecture. Register under a
dedicated unprivileged macOS account, preferably without access to signing
keys, personal accounts or write access to the worktrees. The initial Intel Mac runner is registered with the labels
`self-hosted`, `macOS`, `X64`; run interactively for the first test with `./run.sh`.
Do not post registration tokens or runner credentials to ChatGPT or issues.
Do not enable workflows from external PRs on this runner.

The workflow is triggered only by a newly opened issue from GitHub account
`agcarbajo` (ID 76574534) with *exactly* one of these titles:

- `x910-safe: mac` — no device contact; returns paths/tool availability.
- `x910-safe: camera` — uses the **existing** OBS helper at
  `/Users/agcar/Documents/PS4 Camera/.venv/bin/python` with
  `obs_shot.py`; uploads a single camera image as a private Actions artifact.
- `x910-safe: adb` — explicitly authorized owner-triggered read-only ADB
  discovery. Finds existing ADB on the Mac even if outside the runner PATH;
  if absent, downloads official Google macOS Platform Tools over HTTPS into
  `~/x910-work/ipados/tools/platform-tools` (without sudo or global PATH
  changes), verifies `adb version`, and performs only `adb devices -l`.
  Device serial numbers and raw output are not published. ADB reports devices
  when TWRP/Android exposes ADB; an iPadOS boot may correctly report zero.
  Google download may be unavailable if the host has no network access.
- `x910-safe: tablet` — only checks ADB device states, redacts serials,
  and requires local gate file
  `~/.config/x910-bridge/tablet-available`. Owner must first confirm the
  tablet is free; remove the gate whenever another agent uses the device.

The camera integration follows the existing `tools/host/x910_photo_loop.sh`,
which specifically uses the OBS helper, not AVFoundation. OBS must be running,
its WebSocket interface configured locally, and the existing helper working.
No OBS password is copied into GitHub.

Results appear under **Actions → X910 read-only bridge → Run → Artifacts**
as `x910-bridge-report` (JSON and, for a successful camera test, PNG).
GitHub Actions must be enabled on the default branch: merge this reviewed PR
before creating the first issue. Runs are not continuous and won't automatically
resume work in ChatGPT between user messages.

## Working paths

- Published repository: `~/x910-build/27/publish/UniXNU-x910`
- Device worktree: `~/x910-build/27/UniXNU-x910-ipados27`
- Shared: `~/x910-build/27/UniXNU-ipados27`,
  `UniXNU-sheng-ipados27`, `UniXNU-sm8550-common-ipados27`
- Payloads and rounds: `~/x910-build/27/x910-payload{,/rounds}`
- Host work: `~/x910-work/ipados`, `~/Proyectos/x910-setup`
- iPadOS inputs: `/Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446`
- iPadOS project: `/Volumes/DATA/Proyectos/x910/iPad OS`

No secrets, unique device identifiers or full log archives are emitted by
the initial probes. Do not upload raw log archives or camera images containing
personal information without review.

## Later write-enabled rounds

The owner separately authorizes *future* controlled writes to X910's ESP and
iPadOS partition. This starter workflow intentionally **does not** implement
them. A future PR must introduce an explicit write mode, backup + hashes,
verified target partitions, one-test-at-a-time locking, rollback to the
current approved use state (repository currently documents use28), safe
timeouts, and device-availability/owner approval checks. Never run arbitrary
commands from issue bodies, titles, PRs, or artifacts.
