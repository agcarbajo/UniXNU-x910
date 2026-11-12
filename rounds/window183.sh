#!/bin/zsh
# window183: use26t = the use26 state end to end (addon use27a, helper gest29: landscape swapped by default). Was window182: use25t = the use25 state end to end (kernel r82, menu v180, ADT bl13, addon use26a = use25a + helper gest28: autorotation
# turned one quarter back). Checks: boot, helper autorot boot + HID feed, sensors service 0x190, charger, locationd, memory, Home photo.
# Restores the use state (use25, APPROVED) at the end.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
LBL=use26t; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v180-ipados27-use24.toml"
echo "START $(date +%H:%M:%S) battery $(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=20 zsh round.sh $P/r82-kernel.macho "$MENU" $LBL $P/use27a $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 5; rem "homebutton"; sleep 3; shot home
  for k in {1..12}; do sleep 10; rem "ioprop /chosen x910-qrtr-text"; tail -1 $L | grep -q "190:" && break; done
  sleep 10; rem "ioprop /chosen x910-ssc-stats"; rem "ioprop /chosen x910-charger"; rem "alive locationd"; rem "sysctl hw.activecpu"; rem "mem 12"
  rem "filetail /private/var/mobile/Library/Logs/x910-autorot-flip 50"; rem "filetail /private/var/mobile/Library/Logs/x910-autorot-turn 50"
  rem "open-fbs com.apple.Preferences"; sleep 8; shot settings; rem "homebutton"; sleep 4; shot home2
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW183-DONE
