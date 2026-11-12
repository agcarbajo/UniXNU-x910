#!/bin/zsh
# window28: use12t = r46 + v130 + addon use12t (use11 + remote + waitready/reboot) + ADT bl8, SCAN=0 SCRUB=0. The Mac sweeps BKS brightness
# (CoreBrightness's slider value) and raw DCS levels over Wi-Fi with a camera photo per step, then reboots the tablet. Restores use11.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; L=$R/remote-use12t.log
O=${X910_ROOT:-/tmp}/artifacts/use12t-sweep; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r46-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" use12t $P/use12t $P/bl8k/kernel.macho.adt > $R/round-use12t.log 2>&1; echo "USE12T-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do
  sleep 10
  out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }
done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 25
rem "open-fbs com.apple.Preferences"; sleep 6
for s in 0.05 0.1 0.2 0.3 0.4 0.5 0.6 0.7 0.8 0.9 1.0; do
  echo "== bks $s" >> $L; rem "bksset $s"; sleep 3; rem "blinfo"; shot bks-$s
done
for lvl in 64 128 256 384 512 640 768 1024 1280 1536 1792 2047; do
  echo "== dcs $lvl" >> $L; rem "bl $lvl"; sleep 2; shot dcs-$lvl
done
rem "bksset 0.5"; sleep 2
rem "homebutton"; sleep 6; shot home
rem "alive backboardd" "alive iconservicesagent" "alive SpringBoard" "icontest wifi,battery,camera"
rem --out $R/remote-use12t-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SWEEP-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "USE12T-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-use12t.log
zsh $R/make-use12.sh $P/r46-kernel.macho
