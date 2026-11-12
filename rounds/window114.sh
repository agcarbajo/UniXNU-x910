#!/bin/zsh
# window114: t3 = r60 (touch2) + test menu v160 + addon t3a: plugin gl55 (bridge 0045: at most 128 MiB of kept empty GPU blocks per
# device, M2V_KEPT_EMPTY_MIB; t1 backboardd held 442 MiB of them) + helper gest2. Checks: (1) where SpringBoard shows the dock: short slow
# bottom-edge swipes of 10/20/35/50 pt (t2: 63 pt slow and a flick both went Home), a swipe-and-hold (switcher expected), (2) Settings
# icons after t2's purge, (3) YouTube's watch page with a tap on play (t2: the page loads, video waits for a tap; synthetic taps work
# since gest2), memory every 3 s and the MEM rows. Restores use18 at the end.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
settings() { rem "homebutton"; sleep 2; rem "open-fbs com.apple.Preferences"; sleep 4; }
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl11/kernel.macho.adt}
LOGS=/private/var/mobile/Library/Logs
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in t3; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v160-ipados27-test.toml"
  K=$P/r60-kernel.macho; A=$P/t3a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 400"; sleep 10; rem "homebutton"; sleep 4; shot home; rem "mem 15"
  rem --out $R/prof/$LBL/telemetry-start.log "cat $M2V/telemetry.log"
  rem "touchlog 600 $LOGS/touch.log"
  # (1) Dock threshold: slow swipes up from the bottom edge (driver y 1 = landscape bottom, 924 pt high), in Settings.
  settings; sleep 6; shot settings
  rem "touchrot 0"; rem "edge 1"; rem "liftlag 0"
  # SpringBoard (24A446 SBHomeGestureSettings): Home when the lift-off velocity is upward past ~51 pt/s, so each distance is tried lifting
  # while moving (lag 0) and after a ~100 ms pause (liftlag 12: frozen frames 8 ms apart, as a finger that stops before lifting).
  for D in 20 35 50; do
    Y=$(python3 -c "print('%.4f' % (0.998 - $D / 924.0))")
    for LAG in 0 12; do
      rem "liftlag $LAG"; echo "DOCK $D PT LAG $LAG $(date +%H:%M:%S)" >> $L
      rem "swipe 0.50 0.998 0.50 $Y 350"; sleep 2.5; shot "dock-$D-$LAG"; settings
    done
  done
  rem "liftlag 0"
  echo "HOLD $(date +%H:%M:%S)" >> $L
  rem "liftlag 70"; rem "swipe 0.50 0.998 0.50 0.80 400"; sleep 2.5; shot "hold"; rem "liftlag 0"; settings
  rem "edge 0"; rem "homebutton"; sleep 4
  # (3) YouTube: watch page, tap on the player's play button (landscape 0.52, 0.47 with Safari's sidebar open, t2 yt shots).
  echo "YOUTUBE-BEGIN $(date +%H:%M:%S)" >> $L
  rem "open-url https://www.youtube.com/watch?v=aqz-KE-bpKQ"
  sleep 20; shot yt-page; rem "tap 0.52 0.47"; echo "TAP $(date +%H:%M:%S)" >> $L
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-30; rem --out $R/prof/$LBL/telemetry-yt30.log "cat $M2V/telemetry.log"
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-60
  for i in {1..10}; do sleep 3; rem "mem 14"; done
  shot yt-90; rem --out $R/prof/$LBL/telemetry-yt90.log "cat $M2V/telemetry.log"
  rem "homebutton"; sleep 5; rem "mem 15"
  rem --out $R/prof/$LBL/telemetry-end.log "cat $M2V/telemetry.log"
  rem --out $R/prof/$LBL/touch.log "cat $LOGS/touch.log"
  rem --out $R/remote-$LBL-helper.out "cat $LOGS/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW114-DONE
