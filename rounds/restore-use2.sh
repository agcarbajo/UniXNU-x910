#!/bin/zsh
# After a test round: put the use state back. use4 (kernel r17 sealed with the v84 args, addon app4 = WiFi + helper (gated) + apps, menu
# v84) when its files exist and validate, else use2 (use2k kernel, its addon, menu v76). The ADT stays as installed.
# Usage: restore-use2.sh <dir with the kernel.macho/.gpuaddon/.trustcache now on the ESP> <menu toml now on the ESP>
set -u
P=~/x910-build/27/x910-payload; cd "${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}" || exit 1
K=$1; M=$2
h() {shasum -a 256 "$1" | cut -c1-64}
UK=$P/use2k; UA=$P/use2k; UM=config/x910-ufs-root-v76-ipados27-use2.toml; TAG=use2
if [ -f $P/use4k/kernel.macho ] && [ -f $P/app4/kernel.macho.gpuaddon ] && [ -f $P/app4/kernel.macho.trustcache ]; then
  cp $P/app4/kernel.macho.gpuaddon $P/app4/kernel.macho.trustcache $P/use4k/ 2>/dev/null
  /opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py $P/use4k/kernel.macho --adt $P/use4k/kernel.macho.adt --trustcache $P/use4k/kernel.macho.trustcache --gpuaddon $P/use4k/kernel.macho.gpuaddon --initrd $P/use4k/x910-data27.dbr > $P/use4k/run_adt.log 2>&1
  if tail -1 $P/use4k/run_adt.log | grep -q PASS; then UK=$P/use4k; UA=$P/use4k; UM=config/x910-ufs-root-v84-ipados27-use4.toml; TAG=use4; fi
fi
# use5 (kernel r28 + v94 args: use4 + x910-backlight=1 x910-tweaks=1, addon app12) once validated: use5k/APPROVED written by hand.
if [ -f $P/use5k/APPROVED ] && [ -f $P/use5k/kernel.macho ] && tail -1 $P/use5k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use5k; UA=$P/use5k; UM=config/x910-ufs-root-v96-ipados27-use5.toml; TAG=use5
fi
# addon1: use4f = use4 on a kernel with the addon-truncate fix (r36+; r17 re-corrupts a file whenever the last addon had a longer copy).
if [ -f $P/use4fk/APPROVED ] && [ -f $P/use4fk/kernel.macho ] && tail -1 $P/use4fk/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use4fk; UA=$P/use4fk; UM=config/x910-ufs-root-v84-ipados27-use4.toml; TAG=use4f
fi
# use9 = r40 (120 Hz from display start) + v120 (v84 - sheng-dpu=2 + x910-audio=1) + addon use9a (Speaker HAL plug-in, new helper,
# dasd placeholder), use4f's ADT; preferred once use9k/APPROVED exists (written after a verified use9t boot).
if [ -f $P/use9k/APPROVED ] && [ -f $P/use9k/kernel.macho ] && tail -1 $P/use9k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use9k; UA=$P/use9k; UM=config/x910-ufs-root-v120-ipados27-use9.toml; TAG=use9
fi
# use10 = r43 + v129 (use9 + sheng-gpu-dcvs=3 + x910-backlight=1) + ADT bl8 + addon use10a (landscape: CA_MAIN_DISPLAY_ORIENTATION=1 +
# orientation held by the helper); preferred once use10k/APPROVED exists (written after a verified use10t boot).
if [ -f $P/use10k/APPROVED ] && [ -f $P/use10k/kernel.macho ] && tail -1 $P/use10k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use10k; UA=$P/use10k; UM=config/x910-ufs-root-v129-ipados27-use10.toml; TAG=use10
fi
# use11 = use10 on r45 (union-eof: Core Image libraries, widgets) + addon use11a (iconservicesagent CI_ENABLE_METAL_GPU=1, helper with
# 300 MB limits); preferred once use11k/APPROVED exists.
if [ -f $P/use11k/APPROVED ] && [ -f $P/use11k/kernel.macho ] && tail -1 $P/use11k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use11k; UA=$P/use11k; UM=config/x910-ufs-root-v129-ipados27-use10.toml; TAG=use11
fi
# use12 = use11 on r46 (bl12: brightness curve over 1000 nits) + addon use12a (the helper's remote server on TCP 7910 in the use state);
# preferred once use12k/APPROVED exists.
if [ -f $P/use12k/APPROVED ] && [ -f $P/use12k/kernel.macho ] && tail -1 $P/use12k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use12k; UA=$P/use12k; UM=config/x910-ufs-root-v129-ipados27-use10.toml; TAG=use12
fi
# use13 = use12 on r49 with x910-apps=2 (the owner's apps over /System/Library/CoreServices: one view per mount point, the staged apps'
# widgets load again; with x910-apps=1 they were blank); menu v140. Preferred once use13k/APPROVED exists.
if [ -f $P/use13k/APPROVED ] && [ -f $P/use13k/kernel.macho ] && tail -1 $P/use13k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use13k; UA=$P/use13k; UM=config/x910-ufs-root-v140-ipados27-use13.toml; TAG=use13
fi
# use14 = use13 on r50 (OpenGL ES and EL0 nojop by default: Geometry Dash draws) + addon use14a (plugin gl20, newer helper); menu v142
# (v140's args). Preferred once use14k/APPROVED exists.
if [ -f $P/use14k/APPROVED ] && [ -f $P/use14k/kernel.macho ] && tail -1 $P/use14k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use14k; UA=$P/use14k; UM=config/x910-ufs-root-v142-ipados27-use14.toml; TAG=use14
fi
# use15 = use14 on r51 with x910-apps=3 (Geometry Dash bound over /Applications/Measure.app: a normal foreground app, widgets kept) + addon
# use15a (gl21); menu v147 (v140 with x910-apps=3). Preferred once use15k/APPROVED exists.
if [ -f $P/use15k/APPROVED ] && [ -f $P/use15k/kernel.macho ] && tail -1 $P/use15k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use15k; UA=$P/use15k; UM=config/x910-ufs-root-v151-ipados27-use15.toml; TAG=use15
fi
# use17 (2026-11-09) = r58 sealed with the v156 args (use16) + ADT bl11 (bl9 + /defaults kern.vm_compressor=2: no swap, no freezer; the
# freezer's swap hung the system) + addon use17a (surface twin + slim GMEM + translator 0034-0038; helper with vm.freeze_enabled=0;
# Geometry Dash without its 60 cap); menu v156. Preferred once use17k/APPROVED exists (written after a verified use17t boot).
if [ -f $P/use17k/APPROVED ] && [ -f $P/use17k/kernel.macho ] && tail -1 $P/use17k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use17k; UA=$P/use17k; UM=config/x910-ufs-root-v159-ipados27-use17.toml; TAG=use17
fi
# use18 (2026-11-09 night) = use17 with addon use18a (plugin gl52: translator 0039-0044 levers on in backboardd: shadow copy back,
# padded rows and read-only textures in place, heap textures at the device's size; perf42: animation time lost 44 % -> 32 %); menu
# v161. Preferred once use18k/APPROVED exists (written after a verified use18t round).
if [ -f $P/use18k/APPROVED ] && [ -f $P/use18k/kernel.macho ] && tail -1 $P/use18k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use18k; UA=$P/use18k; UM=config/x910-ufs-root-v161-ipados27-use18.toml; TAG=use18
fi
# use19 (2026-11-09 evening) = kernel r62 (touch polling 1 ms while touched; dot-pitch 239 ppi so SpringBoard's home-gesture thresholds
# are no longer 0: dock, app switcher and Home by distance and speed again) + addon t2a (plugin gl54: Settings icons) ; menu v162.
# Preferred once use19k/APPROVED exists (written after a verified use19t round).
if [ -f $P/use19k/APPROVED ] && [ -f $P/use19k/kernel.macho ] && tail -1 $P/use19k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use19k; UA=$P/use19k; UM=config/x910-ufs-root-v162-ipados27-use19.toml; TAG=use19
fi
# use20 (2026-11-09 night) = kernel r63 (bootstrap page tables for windows up to 16 GiB) + ADT bl12r (7.5 GiB RAM window; loader
# ram1 takes the largest run if it does not fit) + addon use20a (plugin gl56: icon glyphs via linked functions with constants); menu
# v165. Preferred once use20k/APPROVED exists (written after a verified use20t round).
if [ -f $P/use20k/APPROVED ] && [ -f $P/use20k/kernel.macho ] && tail -1 $P/use20k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use20k; UA=$P/use20k; UM=config/x910-ufs-root-v165-ipados27-use20.toml; TAG=use20
fi
# use21 (2026-11-09 night) = kernel r65 (apps4: GD and the staged apps' widgets in one /Applications view; sigp1 CPU start fix; no
# colour bars) + loader q2 (quiet boot) + ADT bl12r + addon use21a (use20a + helper gest5); menu v169. Preferred once use21k/APPROVED
# exists (written after a verified use21t round).
if [ -f $P/use21k/APPROVED ] && [ -f $P/use21k/kernel.macho ] && tail -1 $P/use21k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use21k; UA=$P/use21k; UM=config/x910-ufs-root-v169-ipados27-use21.toml; TAG=use21
fi
# use22 (2026-11-10 night) = use21 + 12 GiB RAM window: kernel r67 (compressor pool capped at 4 GiB over 8 GiB; lean GPU prologue
# option off) + loader q3 (ram2: window across the UEFI's RBIN reserve) + ADT bl13 + addon use21a; menu v175. Preferred once
# use22k/APPROVED exists (written after a verified use22t round).
if [ -f $P/use22k/APPROVED ] && [ -f $P/use22k/kernel.macho ] && tail -1 $P/use22k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use22k; UA=$P/use22k; UM=config/x910-ufs-root-v175-ipados27-use22.toml; TAG=use22
fi
# use23 (2026-11-10, candidate) = use22 + accelerometer autorotation: kernel r79 (FastRPC sensors domain, ldob1/ldob16 on, SSC QMI
# client port, QRTR RESUME_TX fix) + menu v178 (v175 entry 1 + x910-fastrpc=2) + ADT bl13 + addon use23a (use21a + hexagonrpcd +
# HexagonFS + helper gest22 with etc/x910/autorot). Preferred only once use23k/APPROVED exists (the owner's OK after a use23t round).
if [ -f $P/use23k/APPROVED ] && [ -f $P/use23k/kernel.macho ] && tail -1 $P/use23k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use23k; UA=$P/use23k; UM=config/x910-ufs-root-v178-ipados27-use23.toml; TAG=use23
fi
# use24 (2026-11-10 14:00) = use23 + charging (kernel r82: SM5714 programmed, cable in 1 s, Type-C Rp up to 3 A) + locationd kept enabled
# (helper gest27) + HID accelerometer feed; menu v180, ADT bl13, addon use25a. Preferred once use24k/APPROVED exists.
if [ -f $P/use24k/APPROVED ] && [ -f $P/use24k/kernel.macho ] && tail -1 $P/use24k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use24k; UA=$P/use24k; UM=config/x910-ufs-root-v180-ipados27-use24.toml; TAG=use24
fi
# use25 (2026-11-10 17:00) = use24 + helper gest28 (autorotation 90-degree correction, gAutorotTurn 3); addon use26a, same kernel r82,
# menu v180, ADT bl13. Preferred once use25k/APPROVED exists.
if [ -f $P/use25k/APPROVED ] && [ -f $P/use25k/kernel.macho ] && tail -1 $P/use25k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use25k; UA=$P/use25k; UM=config/x910-ufs-root-v180-ipados27-use24.toml; TAG=use25
fi
# use26 (2026-11-10 17:25) = use25 + helper gest29 (landscape sense swapped: flip 2 by default); addon use27a, kernel r82, menu v180,
# ADT bl13. Preferred once use26k/APPROVED exists.
if [ -f $P/use26k/APPROVED ] && [ -f $P/use26k/kernel.macho ] && tail -1 $P/use26k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use26k; UA=$P/use26k; UM=config/x910-ufs-root-v180-ipados27-use24.toml; TAG=use26
fi
# use27 (2026-11-11 night) = use26 + kernel r9x (Edge scheduler initialised, X3 preferred, LaunchServices store kept across boots, GPU
# governor changes) + addon use28a (BTAudioHALPlugin shadowed: no audiomxd/launchd/logd loop; helper lskeep/top). Same menu v180 and
# ADT bl13. Preferred once use27k/APPROVED exists.
if [ -f $P/use27k/APPROVED ] && [ -f $P/use27k/kernel.macho ] && tail -1 $P/use27k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use27k; UA=$P/use27k; UM=config/x910-ufs-root-v180-ipados27-use24.toml; TAG=use27
fi
# use28 (2026-11-11 afternoon) = use27 + hardware video decode (kernel r103 with the Iris decode service, addon iris6c with the video
# firmware and the VideoToolbox plug-in H8.videodecoder). Same menu v180 and ADT bl13. Preferred once use28k/APPROVED exists.
if [ -f $P/use28k/APPROVED ] && [ -f $P/use28k/kernel.macho ] && tail -1 $P/use28k/run_adt.log 2>/dev/null | grep -q PASS; then
  UK=$P/use28k; UA=$P/use28k; UM=config/x910-ufs-root-v193-ipados27-use28.toml; TAG=use28   # v193 = v180 with the entry titled "uso 28"
fi
echo "restoring $TAG"
R=artifacts/xnu-ipados27-x910-use-restore-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p $R
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho $UK/kernel.macho --expect $(h $K/kernel.macho) --record $R/kernel 2>&1 | grep -E '"status"|Error|differs|refus'
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon $UA/kernel.macho.gpuaddon --expect $(h $K/kernel.macho.gpuaddon) --record $R/addon 2>&1 | grep -E '"status"|Error|differs|refus'
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.trustcache $UA/kernel.macho.trustcache --expect $(h $K/kernel.macho.trustcache) --record $R/trust 2>&1 | grep -E '"status"|Error|differs|refus'
# bl6: a round may install a test ADT (round.sh's 5th argument); the use state's ADT goes back when the installed one differs.
if [ -f $K/kernel.macho.adt ] && [ -f $UK/kernel.macho.adt ] && [ "$(h $K/kernel.macho.adt)" != "$(h $UK/kernel.macho.adt)" ]; then
  python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.adt $UK/kernel.macho.adt --expect $(h $K/kernel.macho.adt) --record $R/adt 2>&1 | grep -E '"status"|Error|differs|refus'
fi
X910_MENU=$UM python3 tools/update_ufs_config.py $(h $M) 2>&1 | grep -v '^\s*$' | tail -1
echo RESTORE-DONE
