#!/bin/zsh
# window76: perf16 = r50 + v145 + perf16a (gl21 plugin, apps5 helper): the helper or the plugin? (window75: bisect after perf14/14b (r56 + gl25, slow): perf15a = perf13a again (r50 + v145 + perf10a: gl21, apps4 helper), perf15b =
# r50 + v145 + perf14a (gl25 + apps5 helper). Same app opens.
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
for LBL in perf16; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  K=$P/r50-kernel.macho; MENU="$C/x910-ufs-root-v145-ipados27-perf9.toml"
  A=$P/perf16a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $P/bl8k/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
  
  opens
  sleep 8
  rem --out $R/prof/$LBL/frames-opens.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
  if false; then
    rem "mem 15"
    rem "open-fbs com.robtop.geometryjump"; sleep 45; shot gd-045; rem "mem 15"; rem "homebutton"; sleep 5
    rem --out $R/prof/$LBL/telemetry.log "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
    rem --out $R/prof/$LBL/telemetry-root.log "cat /private/var/root/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
    rem "oslogbg 40 Weather,weather,CFNetwork,libnetwork 100 400"
    rem "open-fbs com.apple.weather"; sleep 12; shot weather-012; sleep 30; shot weather-042
    rem "alive Weather" "alive weatherd"
    rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  fi
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW76-DONE
