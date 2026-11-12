#!/bin/zsh
# window36: gpud2 = r48 + v137 (x910-gles=1, x910-apps=1) + addon gpud2 (system plugin metal1; addons/x910-devtest = gl.devtest (gl3 frontend +
# Turnip 15:23) and plain.devtest (local build of metal1's source + Turnip 16:26 with sheng-tum=l)). Does the screen draw with x910-gles=1 and
# metal1? Which devtest pair gives no device? Restores use12.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
L=$R/remote-gpud2.log; O=${X910_ROOT:-/tmp}/artifacts/gpud2-shots; mkdir -p $O
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && (SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $P/r48-kernel.macho "$C/x910-ufs-root-v137-ipados27-diag2.toml" gpud2 $P/gpud2 $P/bl8k/kernel.macho.adt > $R/round-gpud2.log 2>&1; echo "GPUD2-ROUND-DONE $(date +%H:%M)") &
: > $L; HOST=""
for i in {1..60}; do sleep 10; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; break; }; done
[ -n "$HOST" ] || { echo NO-REMOTE >> $L; wait; exit 1; }
rem "waitready 400"; sleep 20; shot ready
S=/System/Library/Extensions/NativeAdrenoMetal.bundle; G=/System/Library/Extensions/x910-devtest/gl.devtest; N=/System/Library/Extensions/x910-devtest/plain.devtest
rem "ls /System/Library/Extensions/x910-devtest"
rem "devtest $S/NativeAdrenoMetal $S/libvulkan_freedreno.dylib"
rem "devtest $G/NativeAdrenoMetal $S/libvulkan_freedreno.dylib"
rem "devtest $N/NativeAdrenoMetal $S/libvulkan_freedreno.dylib"
rem "devtest $S/NativeAdrenoMetal $G/libvulkan_freedreno.dylib"
rem "devtest $S/NativeAdrenoMetal $N/libvulkan_freedreno.dylib"
rem "devtest $G/NativeAdrenoMetal $G/libvulkan_freedreno.dylib"
rem "devtest $N/NativeAdrenoMetal $N/libvulkan_freedreno.dylib"
rem "mtllib /System/Library/Extensions/AppleMetalGLRenderer.bundle/default.metallib"
rem "gltest"
rem "homebutton"; sleep 5; shot home
rem --out $R/remote-gpud2-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
for p in $(grep -o 'devtest pid [0-9]*' $L | awk '{print $3}'); do rem --out $R/remote-gpud2-devtest-$p.txt "cat /private/var/mobile/Library/Logs/x910-devtest-$p.txt"; done
echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
rem "reboot"
wait
echo "GPUD2-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-gpud2.log
twrp || { echo NO-TWRP; exit 1; }
