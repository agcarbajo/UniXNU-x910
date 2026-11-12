#!/bin/zsh
# window71: wid3 = r55 + v153 (x910-apps=1: Geometry Dash on the Home Screen) + addon perf12b. Owner (use15 entry 5): the staged apps'
# widgets were blank at first and came back after ~10 min, when memory pressure had killed lsd and chronod (JetsamEvent 11:50) and
# launchd restarted them. Does restarting lsd and then chronod once the Home Screen is up bring the widgets back at once?
# Photos: home before, after lsd, after chronod, after WidgetRenderer. Restores use15.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
LBL=wid3; L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r55-kernel.macho "$C/x910-ufs-root-v153-ipados27-perf12.toml" $LBL $P/perf12b $P/bl8k/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "WID3-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home-000; sleep 30; shot home-030
rem "mem 12"
rem "killproc lsd"; sleep 20; rem "homebutton"; sleep 5; shot home-lsd
rem "killproc chronod"; sleep 30; rem "homebutton"; sleep 5; shot home-chronod
rem "killproc WidgetRenderer"; sleep 30; rem "homebutton"; sleep 5; shot home-renderer
rem "alive chronod" "alive lsd" "alive WidgetRenderer"
rem "mem 12"
rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "WID3-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
