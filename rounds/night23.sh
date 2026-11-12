#!/bin/zsh
# Day chain 23: after night21 (use5d or its skip), audio1 = r31 + v100 (ADSP late start, sheng-audio=3: serve + quiet test tone,
# X910 CS35L45 bring-up, x910-helper sound commands) + app16 (HAL plug-in ShengAudio.driver under audio/). Restores the use state after.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -l 'NIGHT21-DONE\|USE5D-SKIPPED\|USE5-STAGE-FAILED' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1 && [ -f $P/r31-kernel.macho ] && [ -f $P/app16/wifi-addon.json ]; do sleep 30; done
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND audio1 $(date +%H:%M)"
zsh $R/round.sh $P/r31-kernel.macho "$C/x910-ufs-root-v100-ipados27-audio1.toml" audio1 $P/app16 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-audio1-END $(date +%H:%M)"
echo NIGHT23-DONE
