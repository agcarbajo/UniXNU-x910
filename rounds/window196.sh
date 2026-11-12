#!/bin/zsh
# window196 (2026-11-11): iris1 = the video core's stage 1 (package/X910Iris.cpp): test menu v188 (v185 args, x910-iris=3,
# x910-iris-delay=70), kernel $KERNEL (r97), addon $ADDON (iris1a = perf72a recipe + the video firmware in fw/). The driver starts
# 70 s after boot: /chosen x910-iris (24 ints: [0] stage, 16 = version read; negative = failed step), x910-iris-text (firmware
# version) and x910-iris-dbg are read every 10 s until the stage settles; then top (idle cost), a Home photo and reboot.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
for LBL in ${=LABELS:-iris1a}; do
  L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
  K=${KERNEL:-$P/r97-kernel.macho}; A=${ADDON:-$P/iris1a}; MENU=${MENU:-$C/x910-ufs-root-v188-ipados27-iris1.toml}
  echo "START $(date +%H:%M:%S) $LBL kernel $K menu $MENU addon $A" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  if connect; then
    rem "waitready 150"
    if dead; then echo "NO-UI" >> $L; python3 $R/x910_rescue.py "$HOST" >> $L 2>&1
    else
      sleep 5; rem "homebutton"; sleep 3; shot home
      for k in {1..14}; do
        rem "ioprop /chosen x910-iris"; dead && break
        S=$(tail -1 $L | sed -n 's/.*ints *\[*\(-*[0-9]*\).*/\1/p'); echo "STAGE '$S' $(date +%H:%M:%S)" >> $L
        case "$S" in 16|-*) break;; esac
        sleep 10
      done
      if ! dead; then
        sleep 6; rem "ioprop /chosen x910-iris"; rem "ioprop /chosen x910-iris-text"; rem "ioprop /chosen x910-iris-dbg"
        rem "top 6 14"; rem "mem 8"; shot end
        rem "open-fbs com.apple.Preferences"; sleep 5; shot settings; rem "homebutton"; sleep 2
        rem "ioprop /chosen x910-iris"; rem "ioprop /chosen x910-iris-dbg"
        rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
        echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
        rem "reboot"
      fi
    fi
  fi
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  grep -a 'x910-iris' $L | cut -c1-400 | tail -8
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW196-DONE
