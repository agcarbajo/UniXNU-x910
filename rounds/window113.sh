#!/bin/zsh
# window113: t2 = r60 (touch2: 1 ms touch polling while a finger is down, TOUCH6 gap/poll stats) + test menu v160 + addon t2a (plugin gl54
# limits1 + helper gest2: synthetic touches with real coordinates (IOHIDFloat is double: every earlier synthetic touch landed at 0,0),
# `liftlag`, an oslog reader that finds the image path again). Checks: (1) Settings icons after purging the icon store (t1: limits table
# filled, same icons still blank -> cached blank renders?), (2) SpringBoard's answer to clean bottom-edge swipes on both candidate long
# edges, with and without the frozen frame the GT9916 sends before every lift (t1 touchlog), (3) YouTube's normal watch page (t1's embed
# URL gave "Video player configuration error 153"), memory every 3 s. Restores use18 at the end.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
settings() { rem "homebutton"; sleep 2; rem "open-fbs com.apple.Preferences"; sleep 4; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
LOGS=/private/var/mobile/Library/Logs
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in t2; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v160-ipados27-test.toml"
  K=$P/r60-kernel.macho; A=$P/t2a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 4; shot home; rem "mem 15"
  rem "touchlog 600 $LOGS/touch.log"
  # (1) Icons: empty the icon store, restart the agent and Settings, then open Settings.
  echo "ICONS-BEGIN $(date +%H:%M:%S)" >> $L
  rem "oslogbg 30 iconservicesagent 100 400"; sleep 1
  rem "iconpurge"; rem "killproc iconservicesagent"; rem "killproc Preferences"; sleep 3
  rem "open-fbs com.apple.Preferences"; sleep 12; shot settings; sleep 12; shot settings2
  # (2) Gestures in Settings, driver coordinates (touchrot 0: x long axis): edge A = y 1, edge B = y 0; short slow swipe (dock expected)
  # and flick (home expected), each without and with one frozen frame before the lift.
  echo "GESTURES-BEGIN $(date +%H:%M:%S)" >> $L
  rem "oslogbg 150 SpringBoard 100 6000"; sleep 1
  rem "touchrot 0"; rem "edge 1"
  for E in A B; do
    if [ $E = A ]; then Y0=0.998; YS=0.930; YF=0.600; else Y0=0.002; YS=0.070; YF=0.400; fi
    for LAG in 0 1; do
      rem "liftlag $LAG"
      echo "EDGE $E LAG $LAG SHORT $(date +%H:%M:%S)" >> $L
      rem "swipe 0.50 $Y0 0.50 $YS 450"; sleep 3; shot "short-$E$LAG"; settings
      echo "EDGE $E LAG $LAG FLICK $(date +%H:%M:%S)" >> $L
      rem "swipe 0.50 $Y0 0.50 $YF 120"; sleep 3; shot "flick-$E$LAG"; settings
    done
  done
  rem "liftlag 0"; rem "edge 0"; rem "homebutton"; sleep 4
  # (3) YouTube's watch page, memory every 3 s.
  echo "YOUTUBE-BEGIN $(date +%H:%M:%S)" >> $L
  rem "open-url https://www.youtube.com/watch?v=aqz-KE-bpKQ"
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-30; rem --out $R/prof/$LBL/telemetry-yt30.log "cat $M2V/telemetry.log"
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-60
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-90; rem --out $R/prof/$LBL/telemetry-yt90.log "cat $M2V/telemetry.log"
  rem "homebutton"; sleep 5; rem "mem 15"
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
echo WINDOW113-DONE
