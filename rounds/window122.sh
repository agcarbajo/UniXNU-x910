#!/bin/zsh
# window122: gd4 = the merged Geometry Dash option. r64 (x910-apps=4: one union view over /Applications from Data's ngpu/apps4 =
# a one-time copy of the OS's 52 staged system apps + Geometry Dash; owner-staged-apps skipped) sealed with menu v166 (v163 args with
# x910-apps=4, loader ram1), ADT bl12r, addon use20a. The first boot copies ~760 MB before launchd, so it is slower.
# Checks: Home Screen widgets (Weather, Calendar, Notes...), Geometry Dash opens and draws, Weather/Notes open, then a pause (flag
# file rounds/flag-gd4, at most 6 min) for live checks of the Multitasking settings and the dock drag. Restores use20.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..90}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
rm -f $R/flag-gd4
for LBL in gd4; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v166-ipados27-apps4test.toml"
  K=$P/r64-kernel.macho; A=$P/use20a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=120 PHOTOS_EVERY=10 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 20; rem "homebutton"; sleep 8; shot home; rem "mem 15"
  rem "swipe 0.50 0.50 0.05 0.50 300"; sleep 4; shot home-p2; rem "homebutton"; sleep 4
  rem "open-fbs com.robtop.geometryjump"; sleep 25; shot gd-25s; sleep 15; shot gd-40s; rem "mem 15"
  rem "homebutton"; sleep 5
  for app in com.apple.weather com.apple.mobilenotes com.apple.mobilecal; do rem "open-fbs $app"; sleep 8; shot "app-${app##*.}"; rem "homebutton"; sleep 3; done
  shot home2
  echo "PAUSE $(date +%H:%M:%S)" >> $L
  for i in {1..36}; do [ -f $R/flag-gd4 ] && break; sleep 10; done
  echo "RESUME $(date +%H:%M:%S)" >> $L
  rem --out $R/prof/$LBL/telemetry-end.log "cat $M2V/telemetry.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW122-DONE
