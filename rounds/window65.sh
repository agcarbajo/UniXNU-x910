#!/bin/zsh
# window65: use15s = use15r with helper apps4b (user-type dictionary and URL registration when the system-type one is refused) and lsd's log around a second regapps.
# /private/var/ngpu/apps with LaunchServices at start, etc/x910/register-apps) + ADT bl8. Widgets? Geometry Dash registered, on the
# Home Screen, foreground and drawing? Restores use13.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-use15s.log; mkdir -p $R/use15s-glesir; O=${X910_ROOT:-/tmp}/artifacts/use15s-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r51-kernel.macho "$C/x910-ufs-root-v148-ipados27-use15r.toml" use15s $P/use15s $P/bl8k/kernel.macho.adt > $R/round-use15s.log 2>&1; echo "USE15S-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
rem "homebutton"; sleep 5; shot home-005; sleep 20; shot home-025
rem "alive chronod" "alive WidgetRenderer"
rem --out $R/remote-use15s-helper-early.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
rem "oslogbg 12 lsd,installd,containermanagerd 0x100 200"; sleep 1; rem "regapps"; sleep 12
rem "open-fbs com.robtop.geometryjump"; sleep 15; shot gd-015; sleep 25; shot gd-040; rem "alive GeometryJump" "envof GeometryJump"
rem "find /private/var/mobile/Containers/Data/Application glesir 5" "find /private/var/mobile glesir 4"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem --out $R/use15s-glesir/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
  rem --out $R/use15s-glesir/dump-$(echo $d | md5 | cut -c1-8).log "cat $d/dump.log"
done
rem "homebutton"; sleep 5; shot home-after-gd
rem --out $R/remote-use15s-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "USE15S-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-use15s.log
twrp || { echo NO-TWRP; exit 1; }
