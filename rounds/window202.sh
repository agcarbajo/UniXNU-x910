#!/bin/zsh
# window202 (2026-11-11): vlong = one long playback of = our own MSE test page (rounds/video/web, served by serve.py on the Mac, autoplay muted) playing in Safari in the use configuration (menu v187 = use args, 12 min
# watchdog; kernel $KERNEL r103; addon $ADDON iris7a), measured. The play icon is tapped until the decode service's counters move past
# the preroll (irisdec ... -1 prints "queued N"); then for ~50 s: top, the decoder's counters (rate of access units and pictures),
# the plug-in's lines, photos; stackshots of backboardd and the WebKit GPU process; reboot.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
queued() { rem "irisdec /private/var/ngpu/fw/t240.x9au -1"; tail -1 $L | sed -n 's/.* queued \([0-9]*\) delivered \([0-9]*\).*/\1 \2/p'; }
LBL=${LABELS:-vlong1}; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O $R/prof/$LBL; : > $L
URL=${URL:-https://www.youtube.com/watch?v=aqz-KE-bpKQ}
twrp || { echo NO-TWRP; exit 1; }
FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
K=${KERNEL:-$P/r103-kernel.macho}; A=${ADDON:-$P/iris7a}; MENU=${MENU:-$C/x910-ufs-root-v187-ipados27-use27test.toml}
echo "START $(date +%H:%M:%S) $LBL kernel $K menu $MENU addon $A" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=20 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 150"
  if dead; then echo "NO-UI" >> $L; python3 $R/x910_rescue.py "$HOST" >> $L 2>&1
  else
    sleep 5; rem "homebutton"; sleep 3
    for k in {1..12}; do Q=$(queued); [ -n "$Q" ] && break; sleep 8; done   # the decode service is up
    : > $R/video/web/report.log
    rem "mem 10"; rem "open-url http://${MAC:-192.168.1.47}:8910/${PAGE:-index.html?f=v720l.mp4}"; sleep 6
    for k in {1..${STEPS:-16}}; do
      rem "ioprop /chosen x910-iris-dec"; rem "mem 10"; dead && break
      [ $((k % 3)) = 1 ] && { rem "top 4 12"; rem "ioprop /chosen x910-iris-vt"; shot play$k; }
      echo "STEP $k $(date +%H:%M:%S) $(tail -1 $R/video/web/report.log | cut -c1-110)" >> $L; sleep ${STEP_S:-6}
    done
    rem "ioprop /chosen x910-iris-vt"; rem "ioprop /chosen x910-iris-dec"
    rem "sshot backboardd 4 20 /private/var/mobile/Library/Logs/bb.sshot"; rem --out $R/prof/$LBL/bb.sshot "cat /private/var/mobile/Library/Logs/bb.sshot"
    rem "sshot com.apple.WebKit.GPU 4 20 /private/var/mobile/Library/Logs/wkgpu.sshot"; rem --out $R/prof/$LBL/wkgpu.sshot "cat /private/var/mobile/Library/Logs/wkgpu.sshot"
    rem "sshot videocodecd 3 20 /private/var/mobile/Library/Logs/vcd.sshot"; rem --out $R/prof/$LBL/vcd.sshot "cat /private/var/mobile/Library/Logs/vcd.sshot"
    rem "top 5 12"; rem "mem 8"; echo "COUNT $(queued) $(date +%H:%M:%S)" >> $L; shot end
    echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L; rem "reboot"
  fi
fi
wait
grep -a -E '^(PREROLL|TAP|COUNT|REMOTE|NO-)' $L | tail -16
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW200-DONE
