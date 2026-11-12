#!/bin/zsh
# window59: use14d = r50 + v144 (use14t's args without x910-audio) + addon use14d (gl21: a GL process's log starts at its GL queue) +
# ADT bl8. Why is Geometry Dash black (with its music playing) in the use state's arguments (x910-apps=2) when it draws in glp12
# (x910-apps=1)? gltest, then GD's status lines and frame dumps. Restores use13.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-use14d.log; mkdir -p $R/use14d-glesir; O=${X910_ROOT:-/tmp}/artifacts/use14d-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r50-kernel.macho "$C/x910-ufs-root-v144-ipados27-use14d.toml" use14d $P/use14d $P/bl8k/kernel.macho.adt > $R/round-use14d.log 2>&1; echo "USE14D-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 15; shot ready
rem "gltest"; sleep 3
rem "pathinfo /System/Library/CoreServices/GeometryJump.app"
rem "open-fbs com.robtop.geometryjump"; sleep 15; shot gd-015; sleep 30; shot gd-045; rem "alive GeometryJump"
rem "find /private/var/mobile/Containers/Data/Application glesir 5"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem --out $R/use14d-glesir/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
  rem --out $R/use14d-glesir/dump-$(echo $d | md5 | cut -c1-8).log "cat $d/dump.log"
done
rem "homebutton"; sleep 4; shot home-after-gd
rem --out $R/remote-use14d-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "USE14D-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-use14d.log
twrp || { echo NO-TWRP; exit 1; }
