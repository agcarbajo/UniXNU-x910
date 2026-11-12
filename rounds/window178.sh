#!/bin/zsh
# window178: diag4 = diag3 with kernel r80 + menu v179 (x910-locationd=1): is locationd out of launchd's disabled.plist, does it run or
# crash? Was window176: diag3 = why locationd is not running (CoreMotion: no accelerometer; Weather: location errors). The use22 state (r67, menu
# v175, ADT bl13) with addon diag3a (use21a recipe + helper gest25 `lsdir`): alive locationd, the CrashReporter logs that name it, the
# newest one fetched. Restores use22.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
LBL=diag4; L=$R/remote-$LBL.log; : > $L
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
n=0; until [ -f $P/diag3a/wifi-addon.json ] || [ $n -ge 90 ]; do sleep 10; n=$((n+1)); done; [ -f $P/diag3a/wifi-addon.json ] || { echo NO-ADDON-diag3a; exit 1; }
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v179-ipados27-loc1.toml"
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=20 PHOTOS_EVERY=30 zsh round.sh $P/r80-kernel.macho "$MENU" $LBL $P/diag3a $HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 5; rem "homebutton"
  rem --out $R/remote-$LBL-disabled.plist "cat /private/var/db/com.apple.xpc.launchd/disabled.plist"
  rem "alive locationd"
  rem "lsdir /private/var/mobile/Library/Logs/CrashReporter locationd"
  rem "lsdir /private/var/mobile/Library/Logs/CrashReporter"
  CR=$(grep -a "lsdir /private/var/mobile/Library/Logs/CrashReporter locationd" $L | tail -1 | sed -n 's/.*: [0-9]* | \([^ ]*\) .*/\1/p')
  [ -n "$CR" ] && rem --out $R/remote-$LBL-locationd-crash.ips "cat /private/var/mobile/Library/Logs/CrashReporter/$CR"
  sleep 20; rem "alive locationd"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW178-DONE
