#!/bin/zsh
# window118 (ram7b): r63 = r62 with the native 4K bootstrap page-table pool at 40 pages (16 was 6 GiB: ram7 stopped in
# Lbootstrap_tables_exhausted, MMU off, blue bar only). Also opens the app switcher (owner: black background) with the GPU trace on.
# Was: ram7 = a bigger RAM window. ADT bl12r (bl11 with /chosen darwinboot-memory-size 7.5 GiB) + loader ram1 (menu v163 = v160
# with DarwinBootArm64e-ram1.efi: when the request does not fit one EFI run it takes the largest run, >= 6 GiB, never sits in the menu)
# + kernel r62 + addon t2a. perf18 (8 GiB, ram1) went back to TWRP in 90 s with no kernel log: photos every 8 s catch a panic screen.
# If it boots: hw.memsize, memory rows, YouTube watch page with a tap on play. Restores use19.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..40}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt
LOGS=/private/var/mobile/Library/Logs
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in ram7b; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v163-ipados27-ram1test.toml"
  K=$P/r63-kernel.macho; A=$P/t2a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=150 PHOTOS_EVERY=8 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE $(date +%H:%M)"; continue; }
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 4; shot home
  rem "sysctl hw.memsize"; rem "sysctl hw.physmem"; rem "mem 15"
  # App switcher from Settings: a long swipe up from the bottom edge, held still (switcher, not Home or the dock).
  rem "open-fbs com.apple.Preferences"; sleep 5; rem "open-fbs com.apple.mobilenotes"; sleep 5
  rem "touchrot 0"; rem "edge 1"; rem "liftlag 80"; echo "SWITCHER $(date +%H:%M:%S)" >> $L
  rem "swipe 0.50 0.998 0.50 0.62 500"; sleep 2; shot switcher; sleep 3; shot switcher2; rem "liftlag 0"; rem "edge 0"
  rem "homebutton"; sleep 4
  rem --out $R/prof/$LBL/telemetry-start.log "cat $M2V/telemetry.log"
  echo "YOUTUBE-BEGIN $(date +%H:%M:%S)" >> $L
  rem "open-url https://www.youtube.com/watch?v=aqz-KE-bpKQ"
  sleep 25; shot yt-page; rem "tap 0.52 0.47"; sleep 1; rem "tap 0.52 0.47"
  for i in {1..20}; do sleep 3; rem "mem 14"; done
  shot yt-60; rem --out $R/prof/$LBL/telemetry-yt.log "cat $M2V/telemetry.log"
  rem "homebutton"; sleep 4; rem "mem 15"
  rem --out $R/remote-$LBL-helper.out "cat $LOGS/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG|elapsed' $R/round-$LBL.log | cut -c1-200
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW118-DONE
