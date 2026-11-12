#!/bin/zsh
# window69: gd1 = r50 + v152 (perf9 args - touch delay/probe + sheng-gpu-preempt=0 sheng-gpu-pause-us=250, x910-apps=1, sheng-diag=1,
# no audio) + addon gd1a (plugin gl22: refused frames run their scheduled handlers, wide GL lines drawn at 1; helper screeninfo).
# Geometry Dash freezes ~30 s after it opens (owner, use15 entry 5): run it for 120 s with stackshots of GeometryJump in the
# background, fetch its problems.log status lines (commits/completions every 300 commits) and dump.log, then open Weather.
# What the display advertises to apps (screeninfo: GD sets its frame target from UIScreen.maximumFramesPerSecond). Restores use15.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
LBL=gd1; L=$R/remote-$LBL.log; G=$R/$LBL-glesir; mkdir -p $G $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r50-kernel.macho "$C/x910-ufs-root-v152-ipados27-gd1.toml" $LBL $P/gd1a $P/bl8k/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "GD1-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
rem "screeninfo"
rem "gltest"
# The same app opens as perf10b (r50 + v145, two rings, pause 1000 us) for the A/B: one ring (sheng-gpu-preempt=0), pause 250 us.
echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
for round in 1 2; do
  for app in com.apple.Preferences com.apple.mobilesafari com.apple.mobileslideshow com.apple.AppStore; do
    rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
  done
done
echo "OPENS-END $(date +%H:%M:%S)" >> $L
sleep 8
rem --out $R/prof/$LBL/frames-opens.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
rem "open-fbs com.robtop.geometryjump"; sleep 10; shot gd-010
rem "sshotbg GeometryJump 100 5 /private/var/mobile/Library/Logs/gd.sshot"
for t in 025 040 055 070 085 100; do sleep 15; shot gd-$t; done
rem "alive GeometryJump"
sleep 15; shot gd-125
rem "find /private/var/mobile/Containers/Data/Application glesir 5"
for d in $(grep -o 'find /[^ ]*/glesir$' $L | awk '{print $2}' | sort -u); do
  rem --out $G/problems-$(echo $d | md5 | cut -c1-8).log "cat $d/problems.log"
  rem --out $G/dump-$(echo $d | md5 | cut -c1-8).log "cat $d/dump.log"
done
rem --out $R/prof/$LBL/gd.sshot "cat /private/var/mobile/Library/Logs/gd.sshot"
rem "homebutton"; sleep 5; shot home-after-gd
rem "open-fbs com.apple.weather"; sleep 10; shot weather-010; sleep 20; shot weather-030
rem "alive Weather" "alive weatherd"
rem "homebutton"; sleep 3
rem --out $R/prof/$LBL/frames-mobile.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "GD1-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
