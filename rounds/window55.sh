#!/bin/zsh
# window55: glp10 = gl18 (a GL process dumps its command buffers 600 and 2400 to glesir/dump.log: passes, first 64 draws, target readbacks) -- what does Geometry Dash's black frame hold?
# GL frontend methods) + ADT bl8. The Mac drives it over Wi-Fi: GL renderer metallib check, gltest, Core Image GL, Geometry Dash, logs, reboot.
# Restores use12.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-glp10.log; mkdir -p $R/glp10-glesir; O=${X910_ROOT:-/tmp}/artifacts/glp10-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r49-kernel.macho "$C/x910-ufs-root-v137-ipados27-diag2.toml" glp10 $P/glp10 $P/bl8k/kernel.macho.adt > $R/round-glp10.log 2>&1; echo "GLP10-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"
sleep 20
sleep 5; shot ready
rem "mtldev /System/Library/Extensions/NativeAdrenoMetal.bundle"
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
rem "find /private/var/root/Library/Caches glesir 3" "find /private/var/mobile/Library/Caches glesir 3" "find /private/var/mobile/Containers/Data/Application glesir 5"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem "ls $d"
  rem --out $R/glp10-glesir/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
  rem --out $R/glp10-glesir/dump-$(echo $d | md5 | cut -c1-8).log "cat $d/dump.log"
  for f in $(python3 $R/x910_remote.py --host "$HOST" "ls $d" 2>/dev/null | grep -o '[0-9a-f]\{16\}-t[0-9]*\.[a-z]*' | sort -u | head -120); do
    rem --out $R/glp10-glesir/$f "cat $d/$f"
  done
done
rem --out $R/remote-glp10-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "GLP10-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-glp10.log
twrp || { echo NO-TWRP; exit 1; }
