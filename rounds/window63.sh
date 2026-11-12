#!/bin/zsh
# window63: use15t = r51 (x910-apps=3: Geometry Dash bound over /Applications/Measure.app as a normal app) + v146 (use14d args with
# x910-apps=3, no audio) + addon use14d (gl21) + ADT bl8. Widgets? Geometry Dash on the Home Screen, foreground and drawing? Restores use13.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-use15t.log; mkdir -p $R/use15t-glesir; O=${X910_ROOT:-/tmp}/artifacts/use15t-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r51-kernel.macho "$C/x910-ufs-root-v146-ipados27-use15t.toml" use15t $P/use14d $P/bl8k/kernel.macho.adt > $R/round-use15t.log 2>&1; echo "USE15T-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
rem "homebutton"; sleep 5; shot home-005; sleep 25; shot home-030
rem "alive chronod" "alive WidgetRenderer"
rem "open-fbs com.robtop.geometryjump"; sleep 25; shot gd-025; rem "alive GeometryJump"
for k in 0 1 2 3; do rem "touchrot $k" "tap 0.5 0.68"; sleep 4; shot gd-ok-rot$k; done
rem "touchrot 0"
sleep 3; shot gd-menu
# Play (the big button in the middle), then the first level's card (middle of the screen), under each mapping too
for k in 0 1 2 3; do rem "touchrot $k" "tap 0.5 0.5"; sleep 4; shot gd-play-rot$k; done
sleep 20; shot gd-level-020; sleep 20; shot gd-level-040; rem "alive GeometryJump"
rem "homebutton"; sleep 5; shot home-after-gd
rem "pathinfo /Applications/Measure.app/GeometryJump" "find /private/var/mobile/Containers/Data/Application glesir 5" "find /private/var/mobile glesir 4"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem --out $R/use15t-glesir/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
  rem --out $R/use15t-glesir/dump-$(echo $d | md5 | cut -c1-8).log "cat $d/dump.log"
done
rem --out $R/remote-use15t-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "USE15T-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-use15t.log
twrp || { echo NO-TWRP; exit 1; }
