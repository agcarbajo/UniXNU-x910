#!/bin/zsh
# window61: perf9 = r50 + v145 (diag2's test args with sheng-diag=1: the render server's frame trace with Turnip's per-pass GPU times;
# no audio) + addon use14d (gl21, waitready/unlock helper) + ADT bl8. App opens (Settings, Safari, Photos, App Store) twice, then the
# render server's frames.trace for rounds/prof/frametrace.py: which passes take the GPU's time in an animation. Restores use13.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-perf9.log; mkdir -p $R/prof/perf9; O=${X910_ROOT:-/tmp}/artifacts/perf9-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r50-kernel.macho "$C/x910-ufs-root-v145-ipados27-perf9.toml" perf9 $P/use14d $P/bl8k/kernel.macho.adt > $R/round-perf9.log 2>&1; echo "PERF9-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 15; rem "homebutton"; sleep 5; shot home
echo "OPENS-BEGIN $(date +%H:%M:%S)" >> $L
for round in 1 2; do
  for app in com.apple.Preferences com.apple.mobilesafari com.apple.mobileslideshow com.apple.AppStore; do
    rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3
  done
done
echo "OPENS-END $(date +%H:%M:%S)" >> $L
shot after
sleep 2
rem --out $R/prof/perf9/frames-mobile.trace "cat /private/var/mobile/Library/Caches/com.apple.backboardd/m2v/frames.trace"
rem --out $R/prof/perf9/frames-root.trace "cat /private/var/root/Library/Caches/com.apple.backboardd/m2v/frames.trace"
rem --out $R/remote-perf9-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "PERF9-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-perf9.log
twrp || { echo NO-TWRP; exit 1; }
