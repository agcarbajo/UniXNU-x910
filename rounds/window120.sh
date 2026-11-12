#!/bin/zsh
# window120: use20t = the use20 candidate end to end: r63 (bootstrap page tables up to 16 GiB) sealed with menu v165 (= v162 args, loader
# ram1), ADT bl12r (7.5 GiB window), addon use20a (plugin gl56: bridge 0046 links RenderBox's custom effects whose modules declare
# function constants: icon glyphs; 0045 cap off by default). Purges the icon store again so every icon is drawn with gl56. Checks:
# glyphs in Settings and on the Home Screen, memory, the GPU trace's refusals (custom_effect_fragment must be gone), opens, dock
# gesture, YouTube page. Restores use19 (use20 goes on after approval).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..50}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in use20t; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v165-ipados27-use20.toml"
  K=$P/r63-kernel.macho; A=$P/use20a
  (cd $R && SCAN=0 SCRUB=0 PHOTOS_TOTAL=120 PHOTOS_EVERY=10 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home; rem "mem 15"
  rem "iconpurge"; rem "killproc iconservicesagent"; rem "killproc Preferences"; rem "killproc SpringBoard"; sleep 25
  rem "waitready 200"; rem "homebutton"; sleep 15; shot home-icons
  rem "open-fbs com.apple.Preferences"; sleep 15; shot settings
  rem "touchrot 0"; rem "edge 1"; rem "liftlag 12"; rem "swipe 0.50 0.998 0.50 0.900 350"; sleep 2.5; shot dock; rem "liftlag 0"; rem "edge 0"
  # The owner's dock drag: with the dock shown over Settings, long-press Safari's dock icon and drop it right of centre (a window
  # expected; the owner saw the icon jump off the left edge and fly back to the dock).
  echo "DRAG $(date +%H:%M:%S)" >> $L
  rem "drag 0.23 0.93 0.70 0.45 800 500"; shot drag-after; sleep 3; shot drag-3s
  rem "homebutton"; sleep 4
  for app in com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do rem "open-fbs $app"; sleep 7; shot "app-${app##*.}"; rem "homebutton"; sleep 3; done
  rem "open-url https://www.youtube.com/watch?v=aqz-KE-bpKQ"; sleep 25; shot yt; for i in {1..6}; do sleep 3; rem "mem 14"; done
  rem "homebutton"; sleep 5; shot home3; rem "mem 15"
  rem --out $R/prof/$LBL/telemetry-end.log "cat $M2V/telemetry.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW120-DONE
