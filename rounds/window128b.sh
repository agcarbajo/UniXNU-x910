#!/bin/zsh
# window128b: resume of g2 after the UEFI hung in ScmDxeCompat ("IsArmV8Smc() return TRUE", 2026-11-09 23:14) and the owner rebooted the
# tablet by hand. The ESP still holds g2 (r65 sealed with v168, addon g2a: iconservicesagent Core Image in software). Waits for the helper,
# runs the glyph checks, reboots (loader misc -> TWRP), then restores use21 over g2k/v168.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; LBL=g2
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
L=$R/remote-$LBL-b.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
HOST=""; for i in {1..150}; do out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); break; }; sleep 10; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; echo G2B-NOREMOTE; twrp && X910_ROOT=~/x910-work/ipados zsh $R/restore-use2.sh $P/g2k ${X910_ROOT}/config/x910-ufs-root-v168-ipados27-q2test.toml; exit 1; }
echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L
rem "waitready 400"; sleep 5; rem "sysctl hw.activecpu"
rem "iconpurge"; rem "killproc iconservicesagent"; rem "killproc Preferences"; rem "killproc SpringBoard"; sleep 25; rem "waitready 200"
rem "homebutton"; sleep 10; shot home2
rem "open-fbs com.apple.Preferences"; sleep 15; shot settings; sleep 10; shot settings2; rem "homebutton"; sleep 4
rem "icontest wifi,battery,camera,control-center,gear,search,display,airplay-video"
rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
twrp || { echo G2B-NO-TWRP; exit 1; }
X910_ROOT=~/x910-work/ipados zsh $R/restore-use2.sh $P/g2k ${X910_ROOT}/config/x910-ufs-root-v168-ipados27-q2test.toml
echo WINDOW128B-DONE
