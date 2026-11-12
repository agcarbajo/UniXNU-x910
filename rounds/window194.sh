#!/bin/zsh
# window194 (2026-11-11): use27t = the use27 candidate end to end: kernel $KERNEL (r96) sealed with the v180 use args (no x910-helper=1:
# the helper runs as in use, its remote server through etc/x910/remote), ADT bl13, addon use28a. LABELS (default "use27t use27u"): the
# second boot shows whether the LaunchServices store is kept (x910-ls status -3) and how loaded the system is after boot.
# Checks per boot: UI ready, Home photo, top at ~+60 s and ~+4 min, rotation chain (qrtr 0x190, ssc stats), charger, locationd, CPUs,
# memory, Settings and App Store photos, Geometry Dash photo, short opens + gestures (no traces: use env), clean reboot.
# Restores the use state at the end of each boot (use26 until use27k/APPROVED exists).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
MENU="${MENU:-$C/x910-ufs-root-v180-ipados27-use24.toml}"
K=${KERNEL:-$P/r96-kernel.macho}; A=${ADDON:-$P/use29a}
for LBL in ${=LABELS:-use27t use27u}; do
  L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
  echo "START $(date +%H:%M:%S) battery $(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell cat /sys/class/power_supply/battery/capacity 2>/dev/null) kernel $K addon $A" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=20 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  if connect; then
    rem "waitready 150"
    if ! dead; then
      sleep 5; rem "homebutton"; sleep 3; shot home
      rem "ioprop /chosen x910-ls"; rem "top 8 25"
      for k in {1..10}; do sleep 8; rem "ioprop /chosen x910-qrtr-text"; tail -1 $L | grep -q "190:" && break; done
      rem "ioprop /chosen x910-ssc-stats"; rem "ioprop /chosen x910-charger"; rem "alive locationd"; rem "alive bluetoothd"; rem "alive audiomxd"; rem "sysctl hw.activecpu"; rem "mem 12"
      rem "open-fbs com.apple.Preferences"; sleep 6; shot settings; rem "homebutton"; sleep 3
      rem "open-fbs com.apple.AppStore"; sleep 6; shot appstore; rem "homebutton"; sleep 3
      rem "open-fbs com.apple.mobilesafari"; sleep 6; shot safari; rem "homebutton"; sleep 3
      rem "touchrot 0"; rem "swipe 0.20 0.50 0.85 0.50 250"; sleep 2; shot today; rem "swipe 0.85 0.50 0.20 0.50 250"; sleep 2
      rem "swipe 0.96 0.002 0.96 0.55 350"; sleep 2; shot cc; rem "homebutton"; sleep 2
      rem "edge 1"; rem "liftlag 80"; rem "swipe 0.50 0.998 0.50 0.62 500"; sleep 2; shot switcher; rem "liftlag 0"; rem "edge 0"; rem "homebutton"; sleep 2
      rem "open-fbs com.robtop.geometryjump"; sleep 18; shot gd; rem "homebutton"; sleep 4; shot home2
      rem "top 8 25"; rem "ioprop /chosen x910-cpufreq"; rem "ioprop /chosen x910-gpu-dcvs"; rem "ioprop /chosen x910-x3"; rem "lskeep"; rem "mem 12"
      rem "filetail /private/var/mobile/Library/Logs/x910-autorot-flip 50"
      rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
      echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
      rem "reboot"
    else
      # The use menu pings the watchdog for 4 h: without this the tablet would sit in a dead boot until then.
      echo "NO-UI $(date +%H:%M:%S)" >> $L; sleep 5; python3 $R/x910_rescue.py "$HOST" >> $L 2>&1; sleep 20; rem "reboot"
    fi
  fi
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW194-DONE
