#!/bin/zsh
# window33: gl3 = r48 + v133 (gl2 menu + x910-apps=1, without sheng-buttons and x910-battery: args under 1024 bytes) + addon gl3 (use12-user + plugin with the
# GL frontend methods) + ADT bl8. The Mac drives it over Wi-Fi: GL renderer metallib check, gltest, Core Image GL, Geometry Dash, logs, reboot.
# Restores use12.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-gl3.log; O=${X910_ROOT:-/tmp}/artifacts/gl3-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r48-kernel.macho "$C/x910-ufs-root-v133-ipados27-gl3.toml" gl3 $P/gl3 $P/bl8k/kernel.macho.adt > $R/round-gl3.log 2>&1; echo "GL3-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
rem "mtllib /System/Library/Extensions/AppleMetalGLRenderer.bundle/default.metallib"
rem "gltest"; sleep 3
rem "citest gl -"; sleep 3
rem "alive SpringBoard" "alive backboardd"
rem "open-fbs com.robtop.geometryjump"; sleep 10; shot gd-010
sleep 20; shot gd-030; rem "alive GeometryJump"
sleep 30; shot gd-060; rem "alive GeometryJump"
rem "homebutton"; sleep 5; shot home; sleep 25; shot home-30; rem "alive chronod" "alive WidgetRenderer"
rem "ls /private/var/mobile/Library/Logs"
rem "ls /private/var/mobile/Library/Logs/CrashReporter"
rem --out $R/remote-gl3-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "GL3-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-gl3.log
twrp || { echo NO-TWRP; exit 1; }
