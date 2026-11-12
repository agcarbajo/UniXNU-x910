#!/bin/zsh
# window112: t1 = r58 + test menu v160 (diag, telemetry) + addon t1a: plugin gl54 (limits1: Metal's limits table filled from the runtime's
# own answers; own18 showed iconservicesagent refusing every texture as "too large (max: 0x0)" = blank Settings icons) + helper gest1
# (touchlog recorder of every digitizer event, `edge 1` synthetic edge swipes). Checks: (1) Settings icons and iconservicesagent's log,
# (2) SpringBoard's answer to clean synthetic bottom-edge swipes (short/slow = dock, flick = home) while touchlog records, and the owner's
# own swipes if they make some, (3) YouTube embed autoplaying muted (own18: H.264 1080p, WebContent killed for memory) with memory and
# the runtime's telemetry every few seconds. Restores use18 at the end.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
LOGS=/private/var/mobile/Library/Logs
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in t1; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v160-ipados27-test.toml"
  K=$P/r58-kernel.macho; A=$P/t1a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 4; shot home; rem "mem 15"
  # The recorder runs through the whole round: synthetic swipes and anything the owner does.
  rem "touchlog 420 $LOGS/touch.log"
  # (1) Icons: iconservicesagent's and IconRendering's own lines while Settings opens.
  echo "ICONS-BEGIN $(date +%H:%M:%S)" >> $L
  rem "oslogbg 25 iconservicesagent 100 300"; sleep 1
  rem "open-fbs com.apple.Preferences"; sleep 12; shot settings; sleep 10; shot settings2
  # (2) Gestures, inside Settings: which mapping reaches the bottom edge, then a short slow swipe (dock expected) and a flick (home).
  echo "GESTURES-BEGIN $(date +%H:%M:%S)" >> $L
  rem "oslogbg 70 SpringBoard 100 1500"; sleep 1
  rem "edge 1"
  for rot in 1 2; do
    rem "touchrot $rot"; echo "ROT $rot SHORT $(date +%H:%M:%S)" >> $L
    rem "swipe 0.50 0.998 0.50 0.93 450"; sleep 4; shot "dock-rot$rot"; sleep 3
    rem "open-fbs com.apple.Preferences"; sleep 4
    echo "ROT $rot FLICK $(date +%H:%M:%S)" >> $L
    rem "swipe 0.50 0.998 0.50 0.60 120"; sleep 4; shot "flick-rot$rot"
    rem "open-fbs com.apple.Preferences"; sleep 4
  done
  rem "edge 0"; rem "touchrot 0"; rem "homebutton"; sleep 4
  # (3) YouTube, muted autoplay: memory every 3 s, telemetry three times.
  echo "YOUTUBE-BEGIN $(date +%H:%M:%S)" >> $L
  rem "open-url https://www.youtube.com/embed/aqz-KE-bpKQ?autoplay=1&mute=1&playsinline=1"
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-30; rem --out $R/prof/$LBL/telemetry-yt30.log "cat $M2V/telemetry.log"
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-60; rem --out $R/prof/$LBL/telemetry-yt60.log "cat $M2V/telemetry.log"
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-90; rem --out $R/prof/$LBL/telemetry-yt90.log "cat $M2V/telemetry.log"
  rem "homebutton"; sleep 5; rem "mem 15"
  rem --out $R/prof/$LBL/frames-end.trace "cat $M2V/frames.trace"
  rem --out $R/prof/$LBL/telemetry-end.log "cat $M2V/telemetry.log"
  rem --out $R/prof/$LBL/touch.log "cat $LOGS/touch.log"
  rem --out $R/remote-$LBL-helper.out "cat $LOGS/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW112-DONE
