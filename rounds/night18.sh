#!/bin/zsh
# Day chain 18: after the bks rounds, amp1 = r29 + v98 (ADSP boot + x910-amp=3: power, reset, DEVID of the four CS35L45) + app14.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l NIGHT17-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1 && [ -f $P/r29-kernel.macho ]; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND amp1 $(date +%H:%M)"
zsh $R/round.sh $P/r29-kernel.macho "$C/x910-ufs-root-v98-ipados27-amp1.toml" amp1 $P/app14 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-amp1-END $(date +%H:%M)"
echo NIGHT18-DONE
