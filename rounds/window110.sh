#!/bin/zsh
# window110: saf1 = Safari/YouTube on the use18 addon (use18a) with the test entry (menu v160: diag, GPU trace): does YouTube freeze the
# system (perf38 after a tap, perf42 while loading), and is memory running out first? Memory every 3 s while the page loads, then taps
# on the play button in both landscape->native mappings (touchrot 1, then 2), memory and shots after each.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
for LBL in saf1; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v160-ipados27-test.toml"
  K=$P/r58-kernel.macho; A=$P/use18a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 4; shot home; rem "mem 15"
  echo "SAFARI-BEGIN $(date +%H:%M:%S)" >> $L
  rem "open-url https://www.youtube.com/watch?v=aqz-KE-bpKQ"
  for i in 1 2 3 4 5 6 7 8 9 10; do sleep 3; rem "mem 12"; done
  shot page
  rem "touchrot 1" "tap 0.37 0.57"; echo "TAP1 $(date +%H:%M:%S)" >> $L
  for i in 1 2 3 4 5; do sleep 3; rem "mem 12"; done; shot tap1
  rem "touchrot 2" "tap 0.37 0.57"; echo "TAP2 $(date +%H:%M:%S)" >> $L
  for i in 1 2 3 4 5; do sleep 3; rem "mem 12"; done; shot tap2
  sleep 10; shot tap2-25
  rem "touchrot 0"; rem "mem 15"
  M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
  rem --out $R/prof/$LBL/frames-safari.trace "cat $M2V/frames.trace"
  rem --out $R/prof/$LBL/telemetry.log "cat $M2V/telemetry.log"
  rem "homebutton"; sleep 4; shot home2
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW110-DONE
