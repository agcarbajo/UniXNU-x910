#!/bin/zsh
# window37: gpud3 = gl3 exactly (r48 + v137 + system plugin = rebuilt GL bundle) + helper mtldev: Metal's path step by step.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-gpud3.log; O=${X910_ROOT:-/tmp}/artifacts/gpud3-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r48-kernel.macho "$C/x910-ufs-root-v137-ipados27-diag2.toml" gpud3 $P/gpud3 $P/bl8k/kernel.macho.adt > $R/round-gpud3.log 2>&1; echo "GPUD3-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
rem "mtldev /System/Library/Extensions/NativeAdrenoMetal.bundle"
rem "citest def NMB_LOG_STDERR=1"
rem "ls /System/Library/Extensions/NativeAdrenoMetal.bundle" "ls /private/var/ngpu/addons"
rem "homebutton"; sleep 5; shot home
rem --out $R/remote-gpud3-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
for p in $(grep -o 'mtldev pid [0-9]*' $L | awk '{print $3}'); do rem --out $R/remote-gpud3-mtldev-$p.txt "cat /private/var/mobile/Library/Logs/x910-mtldev-$p.txt"; done
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "GPUD3-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-gpud3.log
twrp || { echo NO-TWRP; exit 1; }
