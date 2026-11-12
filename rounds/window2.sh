#!/bin/zsh
# Window 2: addon app23 (log-user: helper with oslog/oslogbg + logging entitlements; log1 script), then after window1: log1 = r32 + v109
# (gd1 args, ping 640) + app23. Prints WINDOW2-DONE for night26c (perf).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
cd $P && export PATH=~/x910-build/27/bin27:~/x910-build/27/bin:$PATH
python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg log-user metal1/kernel.macho.gpuaddon metal1/kernel.macho.trustcache app23 apps app1-apps etc/x910 log1-etc fw adsp1/fwdir audio audio1-stage progressui logo1/stage > rounds/addon-app23.log 2>&1; echo "ADDON-app23 rc=$?"
until /usr/bin/grep -q 'WINDOW1-DONE' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bcz6y8s8r.output 2>/dev/null; do sleep 30; done
[ -f $P/app23/wifi-addon.json ] || { echo APP23-MISSING; echo WINDOW2-DONE; exit 1; }
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND log1 $(date +%H:%M)"
PHOTOS_TOTAL=900 PHOTOS_EVERY=40 zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-v109-ipados27-log1.toml" log1 $P/app23 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-300
echo "ROUND-log1-END $(date +%H:%M)"
echo WINDOW2-DONE
