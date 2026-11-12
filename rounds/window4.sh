#!/bin/zsh
# Window 4 (owner present): after the files1 round (pid 27765) finishes its restore: files2 = r32 + v111 (audio1 args with sheng-audio=1,
# owner-staged-apps, log-sys, no WiFi, ping 1800) + app25 (mp3 into Files). Then WINDOW2-DONE releases night26c (perf on r34 without
# x910-audio: tells r34 from x910-audio).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
while kill -0 27765 2>/dev/null; do sleep 5; done
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND files2 $(date +%H:%M)"
PHOTOS_TOTAL=2100 PHOTOS_EVERY=30 zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-v111-ipados27-files2.toml" files2 $P/app25 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-300
echo "ROUND-files2-END $(date +%H:%M)"
echo WINDOW2-DONE
