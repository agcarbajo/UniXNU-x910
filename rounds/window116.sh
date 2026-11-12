#!/bin/zsh
# window116: use19t = the use19 candidate end to end: r62 (touch 1 ms polling + dot-pitch 239 ppi) sealed with the use menu v162 (= v161
# args), addon t2a (gl54 limits1 + helper gest2), ADT bl11. Also empties the icon store once on the owner's Data (icons cached blank
# while the Metal limits table was 0) and restarts the icon agent. Approve use19 only if Home Screen, Settings icons, the dock gesture
# and app opens work. Restores use18 at the end (use19 goes on after approval).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
for LBL in use19t; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v162-ipados27-use19.toml"
  K=$P/r62-kernel.macho; A=$P/t2a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home; rem "mem 15"
  rem "iconpurge"; rem "killproc iconservicesagent"; rem "killproc Preferences"; sleep 3
  rem "open-fbs com.apple.Preferences"; sleep 15; shot settings
  rem "touchrot 0"; rem "edge 1"; rem "liftlag 12"; rem "swipe 0.50 0.998 0.50 0.960 350"; sleep 2.5; shot dock; rem "liftlag 0"; rem "edge 0"
  rem "homebutton"; sleep 5; shot home2
  for app in com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes com.apple.mobilesafari; do rem "open-fbs $app"; sleep 6; rem "homebutton"; sleep 3; done
  shot home3; rem "mem 15"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW116-DONE
