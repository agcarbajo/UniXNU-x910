#!/bin/zsh
# window58: use14t = r50 (OpenGL ES + EL0 nojop by default) + v143 (= use13t's v141 args) + addon use14t (gl20 plugin, newer helper,
# waitready/unlock) + ADT bl8: validation of use14. Home Screen (layout, widgets, battery), Geometry Dash: draws? the notice's OK by a
# helper tap under each touchrot mapping, then Play and the first level (Stereo Madness), GL status and dumps. Restores use13 (or use14
# once approved).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-use14t.log; mkdir -p $R/use14t-glesir; O=${X910_ROOT:-/tmp}/artifacts/use14t-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r50-kernel.macho "$C/x910-ufs-root-v143-ipados27-use14t.toml" use14t $P/use14t $P/bl8k/kernel.macho.adt > $R/round-use14t.log 2>&1; echo "USE14T-ROUND-DONE $(date +%H:%M)") &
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
rem "find /private/var/mobile/Containers/Data/Application glesir 5"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem --out $R/use14t-glesir/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
  rem --out $R/use14t-glesir/dump-$(echo $d | md5 | cut -c1-8).log "cat $d/dump.log"
done
rem --out $R/remote-use14t-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "USE14T-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-use14t.log
twrp || { echo NO-TWRP; exit 1; }
