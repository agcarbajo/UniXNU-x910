#!/bin/zsh
# Night chain 14: after night13 (use5b + promotion), ui4 = r27 + v95 (v86 without x910-backlight/sheng-dpu, with x910-apps=1) + app12:
# do the helper's synthetic touches work again without the backlight service? Restores the use state after.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l NIGHT13-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND ui4 $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v95-ipados27-ui4.toml" ui4 $P/app12 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-ui4-END $(date +%H:%M)"
echo NIGHT14-DONE
