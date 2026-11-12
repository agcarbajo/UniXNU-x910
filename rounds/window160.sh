#!/bin/zsh
# window160: sw11 = backboardd CA_DISABLE_SWAP_LAYERS=1 (sw10: a render-server snapshot zoomed x60 shows only the boot spinner: SpringBoard and apps are missing from snapshots, which the Windowed Apps switcher backdrop and drag-and-drop hit tests use) + snaptest, switcher, Control Center, a dock drag over Settings. Was window158: sw10 = helper gest14 snaptest: the snapshot zoomed x60 about the display centre and the plain centre as PNGs (sw8: every snapshot holds a 38x38 box at the centre: is it the whole display drawn ~78x too small?). Was window153: sw8 = helper gest13 snaptest (portrait destination, quarter-turn transforms, lit bounding box: sw7 GPU read of the snapshot is as black as the CPU read, so the render server draws it black). Was window152: sw7 = helper gest12 snaptest (CPU read, GPU read, CPU read again of the same render-server snapshot: sw6 read black through IOSurfaceLock). Was window144: sw6 = helper gest11 snaptest: CARenderServerRenderDisplay / CARenderServerSnapshot (x1, x0.25, into a _UIRenderingBuffer) as SpringBoard's SBCreateSnapshotBelowWindowWithOptions takes the Windowed Apps switcher backdrop (sw5: CA_COLOR_BACKDROPS shows no backdrop layer behind the switcher; the backdrop is a snapshot image). Was window140: sw4 = backboardd CA_DISABLE_BACKDROP_COMPUTE=1 (QuartzCore captures backdrops with a compute kernel, backdrop_capture_compute_tile, in the render server only; CARenderer blur/backdrop are correct in sw2): switcher from Home, Control Center, switcher over Notes on camera. Was window137: sw1 = black app switcher background (Windowed Apps: SBHomeScreenBackdropView, a material blur of the home screen). Helper gest9
# `catest KIND:RADIUS` renders Core Animation's gaussianBlur (layer filter and CABackdropLayer) through CARenderer in a child and reads
# the pixels back; then the switcher from Home and over Notes, and Control Center (another big backdrop blur), on camera. Addon sw11a =
# gl60 + use env + apps15-user. r65 + menu v168 (q2test) + ADT bl12r. Restores use21.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..90}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt
for LBL in ${=LABELS:-sw11}; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v168-ipados27-q2test.toml"
  K=$P/r65-kernel.macho; A=$P/${ADDON:-sw11a}
  echo "START $(date +%H:%M:%S)" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 5
  rem "homebutton"; sleep 6; shot home
  rem "snaptest all"; sleep 2

  # Switcher from Home (swipe up and hold), then Control Center (top-right edge), then the switcher over Notes.
  rem "touchrot 0"; rem "edge 1"; rem "liftlag 80"
  rem "swipe 0.50 0.998 0.50 0.62 500"; sleep 2; shot switcher-home; sleep 2; shot switcher-home2
  rem "homebutton"; sleep 3
  rem "liftlag 0"; rem "swipe 0.96 0.002 0.96 0.55 350"; sleep 3; shot cc; rem "homebutton"; sleep 3
  rem "open-fbs com.apple.mobilenotes"; sleep 5; rem "liftlag 80"; rem "swipe 0.50 0.998 0.50 0.62 500"; sleep 2; shot switcher-notes; rem "liftlag 0"; rem "homebutton"; sleep 3
  echo "DRAG $(date +%H:%M:%S)" >> $L
  rem "open-fbs com.apple.Preferences"; sleep 5; rem "liftlag 12"; rem "swipe 0.50 0.998 0.50 0.900 350"; sleep 2; rem "liftlag 0"
  rem "drag 0.23 0.93 0.70 0.45 800 500"; shot drag-after; sleep 3; shot drag-3s; rem "edge 0"; rem "homebutton"; sleep 3
  for pid in $(grep -a -o 'snaptest pid [0-9]*' $L | awk '{print $NF}'); do
    rem --out $R/prof/$LBL/snaptest-$pid.txt "cat /private/var/mobile/Library/Logs/x910-snaptest-$pid.txt"
  done
  rem --out $R/prof/$LBL/snap-zoom.png "cat /private/var/mobile/Library/Logs/x910-snap-zoom.png"
  rem --out $R/prof/$LBL/snap-centre.png "cat /private/var/mobile/Library/Logs/x910-snap-centre.png"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW160-DONE
