#!/bin/zsh
# window70: perf12 = r55 (two GPU rings fixed: a fence wait checks its own ring, a switch completion is never dropped, the fence interrupt
# drives switches; the per-submission IB/ring/coherence records off with sheng-gpu-ib-log=0) + v153 (perf9 args - touch delay +
# sheng-gpu-ib-log=0, x910-apps=1, sheng-diag=1, no audio) + addon perf12a (plugin gl23: the render server's queues at high priority, so
# it has the first ring alone; telemetry.log every 10 s; helper with mem). A/B against perf10b (r50 + v145) and gd1 (one ring): the same
# app opens. Then memory by process over time, Weather with its log, Geometry Dash 60 s. Restores use15.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
LBL=perf12; L=$R/remote-$LBL.log; G=$R/$LBL-glesir; mkdir -p $G $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r55-kernel.macho "$C/x910-ufs-root-v153-ipados27-perf12.toml" $LBL $P/perf12a $P/bl8k/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "PERF12-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
rem "mem 15"
echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
for round in 1 2; do
  for app in com.apple.Preferences com.apple.mobilesafari com.apple.mobileslideshow com.apple.AppStore; do
    rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
  done
done
echo "OPENS-END $(date +%H:%M:%S)" >> $L
sleep 8
rem --out $R/prof/$LBL/frames-opens.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
rem "mem 15"
# Weather: its log (images whose path has Weather, plus CFNetwork/TLS lines of any process) while it opens
rem "oslogbg 40 Weather,weather,CFNetwork,libnetwork,Security 100 400"
rem "open-fbs com.apple.weather"; sleep 12; shot weather-012; sleep 25; shot weather-037
rem "alive Weather" "alive weatherd"
rem "homebutton"; sleep 5
rem "open-fbs com.robtop.geometryjump"; sleep 30; shot gd-030; sleep 30; shot gd-060
rem "mem 15"
rem "homebutton"; sleep 5
rem "find /private/var/mobile/Containers/Data/Application glesir 5"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem --out $G/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
done
rem --out $R/prof/$LBL/telemetry.log "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
rem --out $R/prof/$LBL/telemetry-root.log "cat /private/var/root/Library/Caches/com.apple.backboardd/m2v/telemetry.log"
rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "PERF12-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
