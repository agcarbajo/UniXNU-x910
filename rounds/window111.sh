#!/bin/zsh
# window111: perf43 = gl53 (Turnip CP stamps written by the BR thread alone) with the use18 levers: where the CP time of long jobs goes.
# Was: window108: perf42 = gl52 (translator 0044: M2V_HEAP_DEVICE_SIZES=1 in backboardd, heap colour textures answer the device's
# size and bind in the heap's memory instead of shadows in Metal's tiles) on the perf40 setup.
# Was: window106: perf40 = gl50 (translator 0042: read-only host-page textures in place within two pages past the memory,
# M2V_READ_OVERSHOOT=1; 0041 logs heap shadows too) on the perf38 setup; YouTube without the tap (perf38 froze after it).
# Was: window104: perf38 = gl49 (translator 0041: M2V_SHADOW_LOG names each shadowed texture and why) on the perf37 setup.
# Was: window103: perf37 = gl48 (Turnip trace ring 65536: 8192 overflowed in animations) + the perf36 levers; Safari taps the
# YouTube video to play it (owner 2026-11-09: video slow or not loading).
# Was: window102: perf36 = gl47 (translator 0040: padded rows in place, M2V_PADDED_IN_PLACE=1 in backboardd; 0039 copy back there too),
# no CP stamps (smoothness A/B against perf32/perf35), Safari YouTube phase.
# Was: window101: perf35 = gl46 (translator 0039 opt-in: M2V_SHADOW_COPY_BACK=1 in backboardd only; perf33/perf34 froze as the widget
# renderer drew with copy back everywhere) + Turnip CP stamps on in backboardd (TU_CP_STAMPS=1) + Safari YouTube phase.
# Was: window100: perf34 = gl45 (gl44 with the Turnip CP stamps off unless TU_CP_STAMPS=1: perf33 froze before the home screen) + 0039,
# ADT bl11, menu v160, Safari YouTube phase.
# Was: window99: perf33 = gl44 (translator 0039: host-page shadows copied back, not merged; Turnip CP stamps 12/13 at each primary's
# first and last packets) + ADT bl11 + menu v160 (test entry + Return to firmware); Safari on a YouTube 60 fps video (owner 2026-11-09).
# Was: window97: perf32 = gl42 (translator 0038: rotation kernel on a 2D grid, no integer division) + ADT bl11 (no swap from /defaults kern.vm_compressor=2, in place of the v158 boot-arg) + menu v157 (GPU trace) on window96. Was: window96: perf31 = gl41 (translator 0037: contiguous row copies merged, Turnip copies rows by one dispatch) + twin + slim + menu v158 (vm_compressor=2: no swap; perf30 hung launching GD). Was: window95: perf30 = no twin. Was: window94: perf29 = gl40 (slim: the A740 GMEM clears of idle colors recorded for the CP_NOP too; A740 has no generic clear) on window93. Was: window93: perf28 = gl39 (slim GMEM with cleared idle colors: their clears become a CP_NOP; inputs read tracked per attachment) on window92. Was: window92: perf27 = gl38 (Turnip trace of transfers, dispatches and each primary's init and closing flush; ring 8192) on window91. Was: window91: perf26 = gl36 (linear texture alignment answered 64: rows the Adreno takes in place, no shadow copies) on window90. Was: window90: perf25 = gl35 (translator 0036: passes with memoryless colors record at their end, one instance, no backings; Turnip slim
# reasons 14/18-21 split by load/store/clear/resolve) + slim on + helper with vm.freeze_enabled=0 at start (perf22/perf24 froze 1-2 s after
# the memorystatus freezer froze AppStore) + menu v157 (kernel GPU trace).
# Was: window89: perf24 = gl33 (translator 0035: Metal's DontCare stores stay DONT_CARE on Turnip, so Core Animation's RGBA16F/R32F scratch
# attachments are no longer resolved to memory every pass and its passes can take the slim tiling) + slim on + menu v157 (kernel GPU
# trace, sheng-gpu-trace=1, in place of log-gpu=1). Geometry Dash right after the measured opens, Weather last (perf23 hung leaving it).
# Was: window88: perf23 = gl32 (slim GMEM also where shaders read input attachments: the first attachment's GMEM descriptors get the slim
# tile pitch; pass trace ds bits 2-7 say why a pass did not go slim; surface twins matched by id and size) + GD without its 60 cap.
# Opens twice: the first warms the new driver's pipeline cache (perf21 spent 20 s compiling), the trace is cut there (frames-warm.trace).
# Was: window87: perf22 = gl31 (slim GMEM also where inputs are declared but no draw reads one) + Geometry Dash without its 60 fps cap (gd120-apps). Was: window86: perf21 = perf19 with plugin gl30 (gl29 + Turnip slim GMEM, TU_SLIM_GMEM=1: passes whose memoryless colors no draw writes
# render with tiles of the surface alone) and helper dlrate (in a child; at the end). Was: window83: perf19 = perf18c with plugin gl27 (translator patch 0034: own PixelFormatView textures list their views, so Turnip keeps
# them tiled and compressed instead of linear). Same opens and CPU profile as perf18c for the A/B; no Reduce Transparency phase; Weather
# opened last for 12 s (owner 2026-11-08: its widget showed Madrid in use16t). Was: window82: perf18c = perf18 again on the 6 GiB setup (perf18/perf18b used ADT bl10 + the ram1 loader: both returned to TWRP in
# 90 s, the 8 GiB window does not boot): r58 + v154 + addon perf18b (gl26 pipeline journal, Turnip perf log mesa.log) + ADT bl9.
# Short (owner 2026-11-08): one pass of opens, the same with Reduce Transparency (measurement only, switched back off), GD 30 s.
# window79: perf18 = r58 (r56 + reboot1 + ping cap 24 h: watchdog pings stop 120 s into a kernel reboot) + v154 (v153 + log-gpu=1: pipeline journal)
# + addon perf18a (gl26: the journal names each pipeline's Turnip shader hashes) + ADT $ADT (bl10 8 GiB if ram8 booted, else bl9).
# window77: the A/B again with the use-state job environment (perf13b-perf16 lacked it): perf17c = r56 + v153 + perf17c (gl25:
# spares capped, IB log off), perf17b = r55 + v153 + perf17b (gl23: render server alone on the high ring, interrupt-driven switches).
# Baseline: perf13a/perf15a (r50 + v145 + perf10a). Each also: memory, telemetry, Geometry Dash 45 s with its GL status lines.
# (window72 was: a clean A/B of the GPU latency work on the same Data state and the same app opens (Settings, Photos, App Store, Notes, twice;
# Safari left out: since the owner's session it restores their pages, a different load from perf10b's). A: perf13a = r50 + v145 + addon
# perf10a (gl21, as perf10b). B: perf13b = r55 + v153 + addon perf12b (gl23: render server alone on the high ring, telemetry.log; helper
# with mem and a safe oslog). B also: memory over time, telemetry, Geometry Dash 45 s, and last (it once crashed the helper) Weather
# with its log. Each round restores use15.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
opens() {
  echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
  for round in 1; do
    for app in com.apple.Preferences com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do
      rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
    done
  done
  echo "OPENS-END $(date +%H:%M:%S)" >> $L
}
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
for LBL in perf43; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v160-ipados27-test.toml"
  K=$P/r58-kernel.macho; A=${ADDON:-$P/perf43a}
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
  rem "sysctl vm.freeze_enabled"; rem "sysctl vm.swap_enabled"; rem "sysctl kern.memorystatus_swap_all_apps"; rem "mem 15"
  # The render server's CPU during the opens (stackshots at 50 Hz, 40 s): what fills the 30-40 ms stalls between its passes.
  rem "sshotbg backboardd 40 50 /private/var/mobile/Library/Logs/bbd.sshot"; sleep 1
  opens
  sleep 5
  rem --out $R/prof/$LBL/frames-warm.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
  rem --out $R/prof/$LBL/telemetry-warm.log "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
  opens
  sleep 8
  rem --out $R/prof/$LBL/frames-opens.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
  M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
  rem --out $R/prof/$LBL/telemetry-opens.log "cat $M2V/telemetry.log"
  rem --out $R/prof/$LBL/shadows.log "cat $M2V/shadows.log"
  rem "mem 15"
  rem "open-fbs com.robtop.geometryjump"; sleep 30; shot gd-030; rem "mem 15"; rem "homebutton"; sleep 5
  rem "find /private/var/mobile/Containers/Data/Application glesir 5"
  for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
    rem --out $R/prof/$LBL/gd-problems.log "cat $d/problems.log"
  done
  rem --out $R/prof/$LBL/telemetry.log "cat $M2V/telemetry.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  # Safari (owner 2026-11-09: YouTube loads slowly, sometimes not at all): a 60 fps video page, 25 s, then home.
  rem --out $R/prof/$LBL/frames-presafari.trace "cat $M2V/frames.trace"
  rem "open-url https://www.youtube.com/watch?v=aqz-KE-bpKQ"; sleep 12; shot safari-12; sleep 13; shot safari-25; rem "mem 15"; rem "homebutton"; sleep 4
  rem --out $R/prof/$LBL/frames-safari.trace "cat $M2V/frames.trace"
  rem "open-fbs com.apple.weather"; sleep 12; shot weather; rem "homebutton"; sleep 4
  rem --out $R/prof/$LBL/frames-end.trace "cat $M2V/frames.trace"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW111-DONE
