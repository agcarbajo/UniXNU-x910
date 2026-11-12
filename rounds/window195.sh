#!/bin/zsh
# window195 (2026-11-11): video step 0 (rounds/video/PLAN.md) = where the time goes when Safari plays a video today, before any
# hardware decoder is built. Test menu v185 args (diag + helper), kernel $KERNEL (r96), addon $ADDON (perf72a = gl60base + helper with the
# rescue port + audio5-stage). Sequence: settle 60 s, top; Safari on the YouTube watch page (H.264 1080p for this browser), photos while
# loading, tap play (landscape ~0.52 0.47 with the sidebar), then every 10 s for 60 s: top 5, mem, photo; stackshots of videocodecd and of
# the WebKit GPU process; the render server's frame trace cut to the playback; back Home, top, reboot.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
URL=${URL:-https://www.youtube.com/watch?v=aqz-KE-bpKQ}
for LBL in ${=LABELS:-vid0a}; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
  K=${KERNEL:-$P/r96-kernel.macho}; A=${ADDON:-$P/perf72a}; MENU=${MENU:-$C/x910-ufs-root-v185-ipados27-perfedge2.toml}
  echo "START $(date +%H:%M:%S) $LBL kernel $K menu $MENU addon $A" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  if connect; then
    rem "waitready 150"
    if dead; then echo "NO-UI" >> $L; python3 $R/x910_rescue.py "$HOST" >> $L 2>&1
    else
      sleep 5; rem "homebutton"; sleep ${SETTLE:-60}; rem "top 8 20"; rem "mem 12"
      rem --out $R/prof/$LBL/frames-before.trace "cat $M2V/frames.trace"
      for c in ${=PRE_CMDS:-}; do rem "${c//+/ }"; done
      rem "filetail /private/var/mobile/Library/Logs/irisdec.log 60"; rem "irismon 150"
      rem "open-url $URL"; sleep 12; shot load-12; rem "ioprop /chosen x910-iris-vt"; sleep 13; shot load-25
      rem "touchrot 0"; rem "swipe ${TAP:-0.52 0.47} ${TAP:-0.52 0.47} 120"; sleep 2; shot tap1; rem "tap ${TAP:-0.52 0.47}"; sleep 4; shot play-04   # synthetic touches: the first only arms the button   # one press of 120 ms on the player's YouTube icon (owner: once)
      rem "sshotbg videocodecd 20 20 /private/var/mobile/Library/Logs/vcd.sshot"
      for k in 1 2 3 4 5 6; do rem "top 5 14"; rem "mem 8"; shot play-$((4 + k * 9)); done
      rem --out $R/prof/$LBL/vcd.sshot "cat /private/var/mobile/Library/Logs/vcd.sshot"
      rem "sshot com.apple.WebKit.GPU 3 20 /private/var/mobile/Library/Logs/wkgpu.sshot"; rem --out $R/prof/$LBL/wkgpu.sshot "cat /private/var/mobile/Library/Logs/wkgpu.sshot"
      rem --out $R/prof/$LBL/frames-play.trace "cat $M2V/frames.trace"
      rem "ioprop /chosen x910-gpu-dcvs"; rem "ioprop /chosen x910-cpufreq"; rem "ioprop /chosen x910-iris-vt"; rem "ioprop /chosen x910-iris-dec"; rem "filetail /private/var/mobile/Library/Logs/irisdec.log 12"
      # vid0c: what died: the crash reports written during the playback attempt (newest names first in the listing).
      rem "lsdir /private/var/mobile/Library/Logs/CrashReporter"
      mkdir -p $R/prof/$LBL/crash
      for f in $(grep -a 'lsdir /private/var/mobile/Library/Logs/CrashReporter' $L | tail -1 | tr '|' '\n' | awk 'NR>1{print $1}' | grep -i -E 'WebKit|videocodec|mediaplayback|Safari|GPU|backboardd|coremedia|JetsamEvent' | head -${CRASHLOGS:-8}); do
        rem --out $R/prof/$LBL/crash/$f "cat /private/var/mobile/Library/Logs/CrashReporter/$f"
      done
      rem "homebutton"; sleep 5; rem "top 5 14"
      rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
      echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
      rem "reboot"
    fi
  fi
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  (cd $R/prof && python3 cuttrace.py $LBL/frames-before.trace $LBL/frames-play.trace $LBL/cut-play.trace && python3 budget.py $LBL/cut-play.trace | head -14 && rm -f $LBL/frames-before.trace $LBL/frames-play.trace) 2>&1 | tail -16
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW195-DONE
