#!/bin/zsh
# window80: perf18b = perf18 with backboardd TU_DEBUG=perf + MESA_LOG_FILE (Turnip perf warnings: UBWC/GMEM fallbacks), app opens only;
# then use16t = the use16 entry as installed for the owner (use16k sealed r58 + v156 + use16a + ADT bl9): home, widgets, opens, reboot.
# (window79 was: perf18 = r58 (r56 + reboot1 + ping cap 24 h: watchdog pings stop 120 s into a kernel reboot) + v154 (v153 + log-gpu=1: pipeline journal)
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
  for round in 1 2; do
    for app in com.apple.Preferences com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do
      rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
    done
  done
  echo "OPENS-END $(date +%H:%M:%S)" >> $L
}
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl10/kernel.macho.adt}
for LBL in perf18b use16t; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  if [ $LBL = perf18b ]; then
    MENU="$C/x910-ufs-root-v155-ipados27-perf18r.toml"; K=$P/r58-kernel.macho; A=$P/perf18b; AD=$ADT
  else
    MENU="$C/x910-ufs-root-v156-ipados27-use16.toml"; K=$P/use16k/kernel.macho; A=$P/use16a; AD=$HOME/x910-build/27/x910-payload-bl9/kernel.macho.adt
  fi
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $AD > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
  rem "mem 15"; rem "a11y"
  opens
  sleep 8
  M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
  if [ $LBL = perf18b ]; then
    rem --out $R/prof/$LBL/mesa.log "cat $M2V/mesa.log"
    rem --out $R/prof/$LBL/frames-opens.trace "cat $M2V/frames.trace"
  else
    shot after-opens; rem "mem 15"
    rem "open-fbs com.apple.Preferences"; sleep 6; shot settings; rem "homebutton"; sleep 4
    rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  fi
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW80-DONE
