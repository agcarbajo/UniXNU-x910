# x910-macos-env

> X910 work from macOS (Hackintosh, Sequoia 15.7.9) — disks, DATA write via ntfs-3g, MacPorts not Homebrew, V45 artifact expiry

Since 2026-11-04 the X910 iPadOS port continues from macOS (Hackintosh, i7-10700K, 32 GB), now Sequoia 15.7.9. Handoff: /Users/agcar/Downloads/handoff-macos-20261104.md. Setup scripts and logs: /Users/agcar/Proyectos/x910-setup/.

- Windows project (RO, NTFS): `/Volumes/DISCO LOCAL/Users/agcar/Desktop/Aplicaciones/Custom Roms/GALAXY TAB S9 ULTRA/iPad OS`. Never write there (tools derive ROOT from script path).
- `/Volumes/DATA` = Windows F: = Seagate ST1000DM003 serial ZN15CKGB, partition UUID A0236809-8FDE-4E92-A002-BA5A21EEB608. Holds Hackintosh backups (HackintoshBackups/) and `Codex/X910-iPadOS27/ipsw/24A446` (treat as RO input). Owner wants the project workspace in `DATA/Proyectos/`.
- Homebrew no longer supports Intel Macs → use MacPorts (/opt/local, 2.12.7). Installed: ntfs-3g, macfuse 5.4.0 (linked /Library/Filesystems/macfuse.fs), android-platform-tools, gh, cmake, ninja, python312, llvm-18, ffmpeg, CLT (xcode-select → CommandLineTools). Xcode.app is still 15.2 (unusable on Sequoia); 16.4 and 26 still to install.
- DATA write: `x910-setup/montar-data-rw.sh` (locates by UUID+model, ntfs-3g, falls back to RO). Must be re-run after every boot. Needs the macFUSE kext approved in Privacy & Security + reboot, and Windows shut down cleanly (hiberfil.sys present → Fast Startup likely). Owner was doing both on 2026-11-04 ~23:10.
- No passwordless sudo: root commands go in a terminal tab for the owner to type the password.
- V45 CI run 41870545958 (b5c97e5) BUILT; artifact `q2q-xnu-source-203` expires 2026-11-07 17:16 UTC — download needs `gh auth login`. No ~/.ssh key yet.
- Camera "USB3.0 Video" present (possible tablet capture).

**How to apply:** check `mount | grep DATA` and kext state first. See [x910-ci-lessons](x910-ci-lessons.md), [no-confirmation](no-confirmation.md).

- 2026-11-07: after a Windows boot, ntfs-3g refuses DATA read-write ("Metadata kept in Windows cache") and mounts it read-only; fix = full Windows shutdown (Shift+Apagar / no fast startup) then `montar-data-rw.sh` again. Meanwhile rounds run from an internal copy: `X910_ROOT=~/x910-work/ipados` (tools/ + config/ copies, own artifacts/, sources -> DATA) honoured by rounds/round.sh, round_finish.sh, restore-use2.sh, window14/15.sh; `X910_BACKUP` for Data backups.
- Owner's space for my files: `/Volumes/macOS Monterey - Datos/x910-work` (the Ventura install's data volume, ~20 GB free; "macOS Ventura" itself is the sealed read-only system volume).

- 2026-11-07: **never run `lldb` on this Mac** (or anything that needs task_for_pid/debugger access): it pops a Developer Tools authorization (SecurityAgent) nobody answers, and every ad hoc signed binary's launch then hangs in state U (builds stall). Fix: `kill -9` the SecurityAgent started at that time. Also never `pkill -f PATTERN` when the pattern is in the running command line (it kills its own shell).
