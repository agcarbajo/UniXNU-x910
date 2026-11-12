#!/bin/zsh
# Day chain 25: addon app18 (app16 + the bl8 brightness helper script) once app17 is built; then, after night24 (gd1) and kernel r32
# (audio buffer through volatile accesses, /backlight properties on the service): audio2 = r32 + v100 + app16, and bl8 = r32 + v102
# (use4 + backlight + helper, ping 480) + app18 + ADT bl8 (syncdbv 0). Restores the use state after each.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -q 'ADDON-app17' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bj9op0ujt.output 2>/dev/null; do sleep 20; done
cd $P && export PATH=~/x910-build/27/bin27:~/x910-build/27/bin:$PATH && python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg app1-user metal1/kernel.macho.gpuaddon metal1/kernel.macho.trustcache app18 apps app1-apps etc/x910 bl8-etc fw adsp1/fwdir audio audio1-stage progressui logo1/stage > rounds/addon-app18.log 2>&1; echo "ADDON-app18 rc=$?"
until /usr/bin/grep -q 'NIGHT24-DONE' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bqbjb4upu.output 2>/dev/null && /usr/bin/grep -q 'BUILD-r32' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/b0iao1t2x.output 2>/dev/null; do sleep 30; done
[ -f $P/r32-kernel.macho ] || { echo R32-MISSING; exit 1; }
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND audio2 $(date +%H:%M)"
zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-v100-ipados27-audio1.toml" audio2 $P/app16 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-audio2-END $(date +%H:%M)"
[ -f $P/app18/wifi-addon.json ] || { echo APP18-MISSING; exit 1; }
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND bl8 $(date +%H:%M)"
zsh $R/round.sh $P/r32-kernel.macho "$C/x910-ufs-root-v102-ipados27-bl8.toml" bl8 $P/app18 ~/x910-build/27/x910-payload-bl8/kernel.macho.adt 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-bl8-END $(date +%H:%M)"
echo NIGHT25-DONE
