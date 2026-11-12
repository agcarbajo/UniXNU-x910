#!/bin/zsh
# window181: chg3 + chg4 = chg1/chg2 with kernel r82 (VBUS every second, Type-C Rp from the USB-PD block on SE9), menu v180
# (x910-battery=3: SE9 clock vote) and addon use25a (helper gest27 locks launchd's disabled.plist after removing locationd: launchd had
# written it back between chg1 and chg2). Was window179/180: chg1 + chg2 = iPadOS charging (kernel r81: SM5714 programmed as the Ubuntu port: cable classified by the MUIC, 500/500 mA
# on a computer port, ENQ4FET) and locationd back (helper gest26 with etc/x910/enable-locationd: removes com.apple.locationd from
# Data's launchd disabled.plist; effective from the next boot), boot autorotation feeding a HID virtual accelerometer too (etc/x910/hidaccel).
# Menu v178 (use23 args: x910-fastrpc=2, x910-battery=1), ADT bl13, addon use25a. Two boots: chg1 edits, chg2 checks locationd/CoreMotion.
# Restores use22 after each.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
n=0; until grep -q "BUILD-r82-OK\|BUILD-r82-FAILED" $R/build-r82.out 2>/dev/null || [ $n -ge 120 ]; do sleep 10; n=$((n+1)); done; grep -q "BUILD-r82-OK" $R/build-r82.out || { echo NO-R82; exit 1; }
n=0; until [ -f $P/use25a/wifi-addon.json ] || [ $n -ge 90 ]; do sleep 10; n=$((n+1)); done; [ -f $P/use25a/wifi-addon.json ] || { echo NO-ADDON-use25a; exit 1; }
MENU="$C/x910-ufs-root-v180-ipados27-use24.toml"
for LBL in chg3 chg4; do
  L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  echo "START $(date +%H:%M:%S) battery $(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=20 zsh round.sh $P/r82-kernel.macho "$MENU" $LBL $P/use25a $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  if connect; then
    rem "waitready 400"; sleep 5; rem "homebutton"; shot home
    rem "ioprop /chosen x910-charger"; rem "alive locationd"
    rem "filetail /private/var/mobile/Library/Logs/x910-helper.out 1500"
    for k in {1..10}; do sleep 15; rem "ioprop /chosen x910-charger"; rem "ioprop /chosen x910-qrtr-text"; tail -1 $L | grep -q "190:" && [ $k -ge 4 ] && break; done
    rem "alive locationd"; rem "cmaccel 8"
    rem "ioprop /chosen x910-charger"; rem "mem 12"
    rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
    echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
    rem "reboot"
  fi
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW181-DONE
