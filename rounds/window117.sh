#!/bin/zsh
# window115 (t4c): r62 = r61 with the dot pitch answered by getDotPitch only (r61 published it on the provider: IOHIDFamily read it, hang t4 / stuck HID t4b); addon t4ca = t2a + SHENG_LOG_GPU=1 in iconservicesagent (full refusal texts of RenderBox pipelines). Was: t4 = r61 (r60 + gest3: the GOP provider publishes dot-pitch 239 ppi, so IOMobileFramebuffer selector 28 / MobileGestalt
# main-screen-pitch is no longer 0; SpringBoard's points-per-millimetre home-gesture thresholds were all 0 and every bottom swipe went
# Home, t3) + test menu v160 + addon t2a (gl54 + helper gest2). Checks with clean synthetic swipes in Settings: short + pause (dock
# expected), swipe and hold (app switcher expected), flick (Home), and a sideways swipe along the bottom edge (previous app). Restores use18.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
settings() { rem "homebutton"; sleep 2; rem "open-fbs com.apple.Preferences"; sleep 4; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
LOGS=/private/var/mobile/Library/Logs
for LBL in t4c; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v160-ipados27-test.toml"
  K=$P/r62-kernel.macho; A=$P/t4ca
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 4; shot home
  rem "touchlog 400 $LOGS/touch.log"
  rem "iconpurge"; rem "killproc iconservicesagent"; sleep 2
  # Safari first, so Settings has a previous app for the sideways swipe.
  rem "open-fbs com.apple.mobilesafari"; sleep 8
  settings; sleep 4; shot settings
  rem "touchrot 0"; rem "edge 1"
  run() { echo "GEST $1 $(date +%H:%M:%S)" >> $L; rem "liftlag $2"; rem "swipe $3"; sleep 2.5; shot "$1"; rem "liftlag 0"; settings; }
  run short20-pause 12 "0.50 0.998 0.50 0.976 350"
  run short40-pause 12 "0.50 0.998 0.50 0.955 350"
  run short40-move 0 "0.50 0.998 0.50 0.955 350"
  run hold 70 "0.50 0.998 0.50 0.800 400"
  run flick 0 "0.50 0.998 0.50 0.600 120"
  run sideways 0 "0.30 0.990 0.60 0.990 300"
  rem "edge 0"; rem "homebutton"; sleep 4
  rem --out $R/prof/$LBL/touch.log "cat $LOGS/touch.log"
  rem --out $R/remote-$LBL-helper.out "cat $LOGS/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW115-DONE
