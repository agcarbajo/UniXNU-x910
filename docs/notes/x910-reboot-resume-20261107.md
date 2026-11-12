# x910-reboot-resume-20261107

> Mac reboot at ~03:00 on 2026-11-07 left round launch3 on the tablet; what to run after the Mac comes back

On 2026-11-07 ~03:00 the owner rebooted the Mac (to give the macOS partition more GB) while round launch3 (kernel r42, menu v126 sheng-gpu-dcvs=3, addon app28) ran on the tablet. round.sh died with the Mac, so the ESP holds the launch3 test kernel/menu as default until restored.

**Why:** the owner asked to leave a round running during the reboot; launch3 needs no photos (logs only).

**Status 05:05:** DATA came back read-only (Windows cache), so window15 runs with `X910_ROOT=~/x910-work/ipados X910_BACKUP=~/x910-work/data27-backup`; new results/notes are in `~/x910-work/ipados` (notes-20261107.md) and must be merged into DATA once it is writable.

**How to apply:** after the reboot: (1) the owner runs `x910-setup/montar-data-rw.sh` (sudo) so /Volumes/DATA is RW (check `mount | grep DATA` = macfuse); (2) run `zsh ~/x910-build/27/x910-payload/rounds/window15.sh` = round_finish.sh launch3 (pull log, scrub PSK, restore use9) → perf5 (sheng-tum=s) → bl10 → Data backup → rot3. Scratchpad notes were copied to `x910-payload/rounds/scratch-20261107/`; GPU latency tools in `rounds/gpu-latency/`. Delete this note once window15 has run. See [x910-menu-default-rule](x910-menu-default-rule.md), [scratchpad-volatile](scratchpad-volatile.md).
