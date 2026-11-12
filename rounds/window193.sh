#!/bin/zsh
# window193 (2026-11-11 night): performance rounds on today's stack (kernel r82 or $KERNEL, ADT bl13, loader q3, addon perf48a = use env +
# CP stamps unless $ADDON). Phases, each with its own frame trace cut: opens (warm + measured), gestures (Today view, App Library pages,
# Control Center, switcher), Geometry Dash 20 s. LABELS="perf60a perf60b" and menu per label through MENU_<label> or the case below.
# perf60a = base (menu v181), perf60b = the same + x910-ddr-vote=16383 (menu v182: DDR/LLCC bandwidth vote, never measured cleanly:
# perf4 mixed it with TU_DEBUG=nocb).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
pull() { rem --out $R/prof/$LBL/frames-$1.trace "cat $M2V/frames.trace" }
opens() {
  echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
  for app in com.apple.Preferences com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do
    rem "open-fbs $app"; sleep 3; rem "homebutton"; sleep 2
  done
  echo "OPENS-END $(date +%H:%M:%S)" >> $L
}
gestures() {
  echo "GEST-BEGIN $(date +%H:%M:%S)" >> $L
  rem "touchrot 0"
  # Today view (widgets) in and out, twice
  for k in 1 2; do rem "swipe 0.20 0.50 0.85 0.50 250"; sleep 1.5; [ $k = 1 ] && shot today-$(date +%H%M%S); rem "swipe 0.85 0.50 0.20 0.50 250"; sleep 1.5; done
  [ -n "${SHOTS:-}" ] && { rem "swipe 0.20 0.50 0.85 0.50 250"; sleep 2; shot today; rem "swipe 0.85 0.50 0.20 0.50 250"; sleep 1.5; }
  # home pages to the App Library and back
  for k in 1 2 3; do rem "swipe 0.85 0.50 0.15 0.50 250"; sleep 1.2; done
  [ -n "${SHOTS:-}" ] && shot library
  for k in 1 2 3; do rem "swipe 0.15 0.50 0.85 0.50 250"; sleep 1.2; done
  rem "homebutton"; sleep 1.5
  # Control Center down and up, twice
  for k in 1 2; do rem "swipe 0.96 0.002 0.96 0.55 350"; sleep 1.5; [ -n "${SHOTS:-}" ] && [ $k = 1 ] && shot cc; rem "homebutton"; sleep 1.5; done
  # the app switcher from Home, twice
  for k in 1 2; do rem "edge 1"; rem "liftlag 80"; rem "swipe 0.50 0.998 0.50 0.62 500"; sleep 2; [ -n "${SHOTS:-}" ] && [ $k = 1 ] && shot switcher; rem "liftlag 0"; rem "edge 0"; rem "homebutton"; sleep 2; done
  echo "GEST-END $(date +%H:%M:%S)" >> $L
}
ADT=${ADT:-$HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt}
M2V=/private/var/mobile/Library/Caches/com.apple.backboardd/m2v
for LBL in ${=LABELS:-perf60a perf60b}; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
  BAT=$(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell cat /sys/class/power_supply/battery/capacity 2>/dev/null | tr -d '\r'); echo "START $(date +%H:%M:%S) battery $BAT" >> $L
  [ "${BAT:-0}" -ge 15 ] || { echo "BATTERY-LOW $BAT"; exit 1; }
  eval "MENU=\${MENU_$LBL:-}"; eval "K=\${KERNEL_$LBL:-${KERNEL:-$P/r82-kernel.macho}}"; eval "A=\${ADDON_$LBL:-${ADDON:-$P/perf48a}}"
  if [ -z "$MENU" ]; then case $LBL in *b) MENU="$C/x910-ufs-root-v182-ipados27-perfddr.toml";; *) MENU="$C/x910-ufs-root-v181-ipados27-perfbase.toml";; esac; fi
  echo "$LBL kernel $K menu $MENU addon $A" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=40 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; continue; }
  rem "waitready 150"; dead && { shot noui-$(date +%H%M%S); echo "NO-UI" >> $L; wait; continue; }; sleep 12; rem "homebutton"; sleep 4; shot home; rem "mem 15"
  if [ -n "${CRASHLOGS:-}" ]; then
    rem "lsdir /private/var/mobile/Library/Logs/CrashReporter"
    mkdir -p $R/prof/$LBL/crash
    for f in $(grep -a 'lsdir /private/var/mobile/Library/Logs/CrashReporter' $L | tail -1 | tr '|' '\n' | awk 'NR>1{print $1}' | head -${CRASHLOGS}); do
      rem --out $R/prof/$LBL/crash/$f "cat /private/var/mobile/Library/Logs/CrashReporter/$f"
    done
  fi
  if [ -n "${TOP:-}" ]; then rem "top 8 30"; rem "sshot launchd 6 20 /private/var/mobile/Library/Logs/launchd.sshot"; rem --out $R/prof/$LBL/launchd.sshot "cat /private/var/mobile/Library/Logs/launchd.sshot"; fi
  for e in ${=PRE_CMDS:-}; do rem "${e//+/ }"; done
  [ -n "${SETTLE:-}" ] && sleep $SETTLE
  opens; sleep 3; pull warm
  opens; for e in ${=AFTER_OPENS_CMDS:-}; do rem "${e//+/ }"; done; sleep 4; pull opens
  dead || { SHOTS= gestures; sleep 2; pull gwarm; }
  dead || { SHOTS=${GSHOTS:-} gestures; sleep 3; pull gest; }
  rem --out $R/prof/$LBL/telemetry.log "cat $M2V/telemetry.log"
  rem "ioprop /chosen x910-cpufreq"
  if [ -n "${PROFILE:-}" ] && ! dead; then
    rem "sshotbg backboardd 44 ${PROFILE_HZ:-60} /private/var/mobile/Library/Logs/bbd.sshot"; sleep 1
    SHOTS= gestures; sleep 6
    rem --out $R/prof/$LBL/bbd.sshot "cat /private/var/mobile/Library/Logs/bbd.sshot"
  fi
  rem "mem 15"
  if [ -n "${TOP:-}" ]; then sleep 5; rem "top 8 30"; fi
  for pr in ${=SSHOT_PROCS:-}; do rem "sshot $pr 3 20 /private/var/mobile/Library/Logs/$pr.sshot"; rem --out $R/prof/$LBL/$pr.sshot "cat /private/var/mobile/Library/Logs/$pr.sshot"; done
  if [ -z "${NOGD:-}" ] && ! dead; then rem "open-fbs com.robtop.geometryjump"; sleep 20; shot gd; rem "homebutton"; sleep 3; pull end; fi
  for e in ${=EXTRA_CMDS:-}; do rem "${e//+/ }"; done
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  twrp && python3 $R/diag27_pull.py "${X910_ROOT:-/tmp}/artifacts/ipados27-logs/$LBL/log.bin" $R/prof/$LBL/diag > $R/prof/$LBL/diag-pull.log 2>&1; echo "DIAG $(tail -1 $R/prof/$LBL/diag-pull.log)"
  (cd $R/prof && python3 cuttrace.py $LBL/frames-warm.trace $LBL/frames-opens.trace $LBL/cut-opens.trace && python3 cuttrace.py $LBL/frames-gwarm.trace $LBL/frames-gest.trace $LBL/cut-gest.trace && python3 smooth.py $LBL/cut-opens.trace $LBL/cut-gest.trace) 2>&1 | tail -3
done
twrp || { echo NO-TWRP; exit 1; }
(cd $R/prof && python3 report.py ${=LABELS:-} && for l in ${=LABELS:-}; do rm -f $l/frames-warm.trace $l/frames-opens.trace $l/frames-gwarm.trace $l/frames-gest.trace $l/diag/diag/latency.frontend.jsonl; done)
echo WINDOW193-DONE
