#!/bin/zsh
# window119: gd3 = Geometry Dash without any union (menu v164 = v160 without x910-apps): the helper registers GD from
# /private/var/ngpu/apps with LaunchServices at start (regapps). x910-apps=1 cost the staged apps' widgets (two unions on
# /Applications), x910-apps=2 left GD in /System/Library/CoreServices never foreground. If GD draws here and the widgets load, one
# entry can have both. Kernel r62, addon t2a. Restores use19.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
for LBL in gd3; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v164-ipados27-gdtest.toml"
  K=${K:-$P/r62-kernel.macho}; A=$P/t2a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 20; rem "homebutton"; sleep 6; shot home
  rem "regapps"; sleep 2
  rem "open-fbs com.robtop.geometryjump"; sleep 20; shot gd-20; sleep 15; shot gd-35
  rem "homebutton"; sleep 5; shot home2
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW119-DONE
