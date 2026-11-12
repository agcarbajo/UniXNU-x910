#!/bin/zsh
# window204 (2026-11-11): window203 plus a live command queue ($R/live-LBL.q). A generic use-configuration boot that runs CMDS (helper commands with + for spaces; SHOT:name takes a photo,
# WAIT:n sleeps) and reboots. Derived from window199 ( (menu v191 = use args +
# x910-iris=4, kernel $KERNEL, addon $ADDON = use recipe + fw with the video firmware and test streams + videodecoders/H8.videodecoder).
# Waits for the decode service, then the helper's `vtdec` on the 1080p60 stream (picture 30 pulled as NV12 -> prof/LBL/vt30.nv12),
# again, the plug-in's lines (/chosen x910-iris-vt), counters, top, CMDS (extra helper commands, `+` for spaces), reboot.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
LBL=${LABELS:-cmd1}; L=$R/remote-$LBL.log; Q=$R/live-$LBL.q; : > $Q; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O $R/prof/$LBL; : > $L
twrp || { echo NO-TWRP; exit 1; }
FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
K=${KERNEL:-$P/r106-kernel.macho}; A=${ADDON:-$P/iris10a}; MENU=${MENU:-$C/x910-ufs-root-v187-ipados27-use27test.toml}
echo "START $(date +%H:%M:%S) $LBL kernel $K menu $MENU addon $A" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=20 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 150"
  if dead; then echo "NO-UI" >> $L; python3 $R/x910_rescue.py "$HOST" >> $L 2>&1
  else
    sleep 5; rem "homebutton"; sleep 3; shot home
    dead || { for c in ${=CMDS:-}; do case "$c" in SHOT:*) shot ${c#SHOT:};; WAIT:*) sleep ${c#WAIT:};; *) rem "${c//+/ }";; esac; done
      # live queue: lines appended to $Q run in order (SHOT:name, WAIT:n, END, else a helper command) until END or $LIVE seconds
      echo "LIVE $(date +%H:%M:%S)" >> $L; n=0; t0=$(date +%s)
      while [ $(( $(date +%s) - t0 )) -lt ${LIVE:-420} ]; do
        m=$(wc -l < $Q | tr -d ' '); [ "$m" -le "$n" ] && { sleep 1; continue; }
        n=$((n+1)); c=$(sed -n "${n}p" $Q); echo "Q$n: $c" >> $L
        case "$c" in SHOT:*) shot ${c#SHOT:};; WAIT:*) sleep ${c#WAIT:};; END) break;; *) rem "$c";; esac
      done
      echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L; rem "reboot"; }
  fi
fi
wait
grep -a -v '^host' $L | cut -c1-500 | tail -${TAIL:-14}
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW199-DONE
