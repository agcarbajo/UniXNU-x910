#!/bin/zsh
# window35: diag1 = r48 + v136 (gl3 menu without x910-gles: x910-apps=1 on) + addon diag1 (use12-user + helper with devtest/pathinfo; system plugin =
# metal1, known good; etc/x910/devtest = the gl3 bundle (frontend with GL methods + Turnip 15:23) and Turnip 16:26 with sheng-tum=l).
# The Mac: devtest on each plugin x Turnip pair (which build gave gl3 no Metal device), Home Screen photos with x910-apps=1 (widgets),
# pathinfo on the /Applications layers, logs, reboot. Restores use12.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-diag1.log; O=${X910_ROOT:-/tmp}/artifacts/diag1-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r48-kernel.macho "$C/x910-ufs-root-v136-ipados27-diag1.toml" diag1 $P/diag1 $P/bl8k/kernel.macho.adt > $R/round-diag1.log 2>&1; echo "DIAG1-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
SYS=/private/var/ngpu/addons/NativeAdrenoMetal.bundle; DT=/private/var/ngpu/etc/x910/devtest
rem "ls $SYS" "ls $DT" "ls $DT/gl.bundle"
rem "devtest $SYS/NativeAdrenoMetal $SYS/libvulkan_freedreno.dylib"
rem "devtest $DT/gl.bundle/NativeAdrenoMetal $SYS/libvulkan_freedreno.dylib"
rem "devtest $SYS/NativeAdrenoMetal $DT/gl.bundle/libvulkan_freedreno.dylib"
rem "devtest $DT/gl.bundle/NativeAdrenoMetal $DT/gl.bundle/libvulkan_freedreno.dylib"
rem "devtest $SYS/NativeAdrenoMetal $DT/tu1626.dylib"
rem "devtest $DT/gl.bundle/NativeAdrenoMetal $DT/tu1626.dylib"
rem "homebutton"; sleep 5; shot home; sleep 30; shot home-35
rem "alive chronod" "alive WidgetRenderer" "alive lsd"
for a in Weather MobileNotes MobileTimer; do
  x=$(python3 $R/x910_remote.py --host "$HOST" "ls /Applications/$a.app/PlugIns" 2>/dev/null | grep -o '[A-Za-z0-9_-]*\.appex' | head -1)
  echo "APPEX $a $x" >> $L
  rem "pathinfo /Applications/$a.app" "pathinfo /Applications/$a.app/PlugIns/$x" "pathinfo /private/var/staged_system_apps/$a.app"
done
rem "pathinfo /Applications" "pathinfo /Applications/GeometryJump.app" "pathinfo /Applications/Preferences.app" "pathinfo /Applications/Preferences.app/PlugIns"
sleep 60; shot home-120
rem "ls /private/var/mobile/Library/Logs"
rem --out $R/remote-diag1-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
for p in $(grep -o 'devtest pid [0-9]*' $L | awk '{print $3}'); do rem --out $R/remote-diag1-devtest-$p.txt "cat /private/var/mobile/Library/Logs/x910-devtest-$p.txt"; done
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "DIAG1-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-diag1.log
twrp || { echo NO-TWRP; exit 1; }
