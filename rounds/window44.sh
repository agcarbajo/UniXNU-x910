#!/bin/zsh
# window44: use13t = r49 + v141 (use10t args + x910-apps=2) + addon use12t (remote, waitready/unlock) + ADT bl8: validation of use13 (widgets, Geometry Dash).
# Widgets on the Home Screen? Geometry Dash on the Home Screen and launching? Restores use12.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-use13t.log; O=${X910_ROOT:-/tmp}/artifacts/use13t-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r49-kernel.macho "$C/x910-ufs-root-v141-ipados27-use13t.toml" use13t $P/use12t $P/bl8k/kernel.macho.adt > $R/round-use13t.log 2>&1; echo "USE13T-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
rem "homebutton"; sleep 5; shot home-005; sleep 30; shot home-035
rem "alive chronod" "alive WidgetRenderer" "pathinfo /System/Library/CoreServices/GeometryJump.app" "pathinfo /Applications/Weather.app" "pathinfo /System/Library/CoreServices/SpringBoard.app"
rem "open-fbs com.robtop.geometryjump"; sleep 20; shot gd-020; rem "alive GeometryJump"
rem "homebutton"; sleep 5; shot home-after-gd
sleep 60; shot home-120
rem --out $R/remote-use13t-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "USE13T-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-use13t.log
twrp || { echo NO-TWRP; exit 1; }
